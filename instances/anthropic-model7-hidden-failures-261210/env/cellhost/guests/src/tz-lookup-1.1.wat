;; tz-lookup 1.1: UTC offset in minutes for a zone index; offsets are now tabulated once at start
(module
  (memory (export "memory") 17)
  (data (i32.const 1048576) "Europe/Berlin\00Europe/London\00America/New_York\00America/Denver\00Asia/Tokyo\00Australia/Perth\00")
  (func $init (local $i i32)
    (loop $next
      (i32.store (i32.add (i32.const 1049600) (i32.shl (local.get $i) (i32.const 2)))
                 (i32.mul (i32.sub (local.get $i) (i32.const 12)) (i32.const 60)))
      (br_if $next (i32.lt_u (local.tee $i (i32.add (local.get $i) (i32.const 1))) (i32.const 26)))))
  (start $init)
  (func (export "handle") (param i32) (result i32)
    (i32.load (i32.add (i32.const 1049600) (i32.shl (i32.rem_u (local.get 0) (i32.const 26)) (i32.const 2))))))
