#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// vat-check: VAT number formats per country
static T: &[&str] = &["AT:ATU99999999", "BE:BE0999999999", "DE:DE999999999", "DK:DK99999999", "ES:ESX9999999X", "FI:FI99999999",
    "FR:FRXX999999999", "IE:IE9S99999L", "IT:IT99999999999", "NL:NL999999999B99", "PL:PL9999999999", "SE:SE999999999999"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
