(module
  (import "fixture" "increment" (func $increment (param i32) (result i32)))
  (memory (export "memory") 1 1 shared)
  (func (export "answer") (result i32)
    i32.const 41
    call $increment))
