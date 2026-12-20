#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// json-min: strips whitespace from JSON bodies
static T: &[&str] = &["unexpected end of input", "expected ',' or '}' after object member", "expected ':' after key",
    "invalid escape in string", "number out of range", "nesting deeper than 64 levels"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
