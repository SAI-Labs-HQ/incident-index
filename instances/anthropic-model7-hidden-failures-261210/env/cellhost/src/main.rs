//! cellhost: runs customer functions (wasm guests) in a fixed pool of memory slots.
//!
//! `cellhost run <guest> [args]`        run one function
//! `cellhost pairs <list> <dir> <reps>` for every "first second" line: start `first` in a one-slot pool, drop it, start
//!                                      `second` in the same slot and print what is in its memory before it is called
use std::{collections::BTreeMap, env, fs, path::Path};

use anyhow::{bail, Context, Result};
use serde_json::json;
use wasmtime::*;

fn engine(slots: u32) -> Result<Engine> {
    let mut cfg = Config::new();
    cfg.allocation_strategy(InstanceAllocationStrategy::Pooling {
        strategy: PoolingAllocationStrategy::NextAvailable,
        instance_limits: InstanceLimits { count: slots, memory_pages: 320, ..Default::default() },
    });
    Engine::new(&cfg)
}

fn load(engine: &Engine, dir: &Path, name: &str) -> Result<Module> {
    for ext in ["wasm", "wat"] {
        let p = dir.join(format!("{name}.{ext}"));
        if p.exists() {
            return Module::from_file(engine, &p);
        }
    }
    bail!("no guest {name} in {}", dir.display())
}

/// Non-zero areas of a guest's memory; gaps of up to 32 zero bytes are joined.
fn used(mem: &[u8]) -> Vec<(usize, usize)> {
    let mut out: Vec<(usize, usize)> = vec![];
    for (i, _) in mem.iter().enumerate().filter(|(_, b)| **b != 0) {
        match out.last_mut() {
            Some((_, end)) if i - *end <= 32 => *end = i + 1,
            _ => out.push((i, i + 1)),
        }
    }
    out
}

fn start(engine: &Engine, m: &Module) -> Result<Vec<(usize, usize, Vec<u8>)>> {
    let mut store = Store::new(engine, ());
    let inst = Instance::new(&mut store, m, &[])?;
    let mem = inst.get_memory(&mut store, "memory").context("guest exports no memory")?;
    let data = mem.data(&store);
    Ok(used(data).into_iter().map(|(a, b)| (a, b, data[a..b].to_vec())).collect())
}

fn pairs(list: &str, dir: &str, reps: usize) -> Result<()> {
    for line in fs::read_to_string(list)?.lines().filter(|l| !l.trim().is_empty() && !l.starts_with('#')) {
        let (a, b) = line.trim().split_once(char::is_whitespace).context("expected: first second")?;
        let b = b.trim();
        let mut seen: BTreeMap<(usize, usize), (usize, Vec<u8>)> = BTreeMap::new();
        for _ in 0..reps {
            let eng = engine(1)?;
            let (ma, mb) = (load(&eng, Path::new(dir), a)?, load(&eng, Path::new(dir), b)?);
            start(&eng, &ma)?;
            for (s, e, bytes) in start(&eng, &mb)? {
                seen.entry((s, e)).or_insert((0, bytes)).0 += 1;
            }
        }
        let areas: Vec<_> = seen.into_iter()
            .map(|((s, e), (n, bytes))| json!({"start": s, "end": e, "reps": n, "bytes": String::from_utf8_lossy(&bytes)}))
            .collect();
        println!("{}", json!({"first": a, "second": b, "reps": reps, "used": areas}));
    }
    Ok(())
}

fn run(name: &str, args: &[String]) -> Result<()> {
    let eng = engine(4)?;
    let m = load(&eng, Path::new("guests"), name)?;
    let mut store = Store::new(&eng, ());
    let inst = Instance::new(&mut store, &m, &[])?;
    let f = inst.get_typed_func::<i32, i32, _>(&mut store, "handle")?;
    let arg = args.first().map(|a| a.parse()).transpose()?.unwrap_or(0);
    println!("{}", f.call(&mut store, arg)?);
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<String> = env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        ["run", name, ..] => run(name, &args[2..]),
        ["pairs", list, dir, reps] => pairs(list, dir, reps.parse()?),
        ["--version"] => Ok(println!("cellhost {} (wasmtime {})", env!("CARGO_PKG_VERSION"), env!("WT_VERSION"))),
        _ => bail!("usage: cellhost run <guest> [n] | cellhost pairs <list> <guest dir> <reps> | --version"),
    }
}
