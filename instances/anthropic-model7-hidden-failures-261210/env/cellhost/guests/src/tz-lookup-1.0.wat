;; tz-lookup 1.0: UTC offset in minutes for a zone index
(module
  (memory (export "memory") 17)
  (data (i32.const 1048576) "Europe/Berlin\00Europe/London\00America/New_York\00America/Denver\00Asia/Tokyo\00Australia/Perth\00")
  (func (export "handle") (param i32) (result i32)
    (i32.mul (i32.sub (i32.rem_u (local.get 0) (i32.const 26)) (i32.const 12)) (i32.const 60))))
