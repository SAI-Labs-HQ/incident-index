#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// slugify: titles to URL slugs
static T: &[&str] = &["ae", "oe", "ue", "ss", "and", "at", "euro", "percent", "plus", "number", "abcdefghijklmnopqrstuvwxyz0123456789-"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
