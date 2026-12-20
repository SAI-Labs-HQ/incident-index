#![no_std]
#![no_main]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! { core::arch::wasm32::unreachable() }
fn pick(table: &[&str], i: i32) -> i32 { let s = table[i as usize % table.len()].as_bytes(); let mut h = 17i32; for b in s { h = h.wrapping_mul(31) ^ unsafe { core::ptr::read_volatile(b) } as i32; } h }
// mail-render 1.2: order mails for the shop customers
static T: &[&str] = &[
    "<html><body><h1>Thank you for your order, {{first_name}}</h1><p>Order {{order_no}} is on its way.</p></body></html>",
    "<html><body><h1>Your invoice {{invoice_no}}</h1><p>Amount due: {{total}} by {{due_date}}.</p></body></html>",
    "<html><body><h1>Reset your password</h1><p>Use this link within 30 minutes: {{link}}</p></body></html>",
];
#[no_mangle] pub extern "C" fn handle(i: i32) -> i32 { pick(T, i) }
