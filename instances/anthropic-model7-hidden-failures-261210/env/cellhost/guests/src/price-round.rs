#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// price-round: prices to the next .95 or .99
static T: &[&str] = &["EUR .95", "CHF .90", "GBP .99", "SEK .00", "DKK .00", "PLN .99", "amount missing", "unknown currency"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
