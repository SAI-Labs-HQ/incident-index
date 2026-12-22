#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// geo-dist: distance to the nearest store
static T: &[&str] = &["Bremen 53.0793 8.8017", "Graz 47.0707 15.4395", "Aarhus 56.1629 10.2039", "Gent 51.0543 3.7174", "Lublin 51.2465 22.5684"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
