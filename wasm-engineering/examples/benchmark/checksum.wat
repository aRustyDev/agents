(module
  (func (export "checksum") (param $iterations i32) (result i32)
    (local $state i32)
    (local $sum i32)
    (local.set $state (i32.const 1))
    (block $done
      (loop $next
        (br_if $done (i32.eqz (local.get $iterations)))
        (local.set $state
          (i32.add (i32.mul (local.get $state) (i32.const 1664525)) (i32.const 1013904223)))
        (local.set $sum (i32.add (local.get $sum) (i32.shr_u (local.get $state) (i32.const 16))))
        (local.set $iterations (i32.sub (local.get $iterations) (i32.const 1)))
        (br $next)))
    (local.get $sum)))
