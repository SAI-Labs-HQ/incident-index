#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// csv-head: column names for order exports
static T: &[&str] = &["order_no;date;customer;country;net;vat;gross", "sku;title;qty;price", "parcel_no;carrier;weight_g;sent_at"];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
