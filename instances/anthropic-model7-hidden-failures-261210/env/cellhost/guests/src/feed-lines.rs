#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// feed-lines: lines of the product feed
static T: &[&str] = &["<g:id>", "<g:title>", "<g:price>", "<g:availability>in_stock</g:availability>", "<g:availability>out_of_stock</g:availability>", "<g:condition>new</g:condition>"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
