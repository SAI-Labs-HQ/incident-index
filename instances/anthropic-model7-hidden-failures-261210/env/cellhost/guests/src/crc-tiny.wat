;; crc-tiny: CRC-32 of the request number, written by hand by the customer (no toolchain)
(module
  (memory (export "memory") 17)
  (func (export "handle") (param $c i32) (result i32) (local $i i32)
    (local.set $c (i32.xor (local.get $c) (i32.const -1)))
    (loop $bit
      (local.set $c (i32.xor (i32.shr_u (local.get $c) (i32.const 1))
        (i32.and (i32.const 0xedb88320) (i32.sub (i32.const 0) (i32.and (local.get $c) (i32.const 1))))))
      (br_if $bit (i32.lt_u (local.tee $i (i32.add (local.get $i) (i32.const 1))) (i32.const 32))))
    (i32.xor (local.get $c) (i32.const -1))))
