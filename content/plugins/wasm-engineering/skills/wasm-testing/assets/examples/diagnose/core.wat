(module
  (import "fixture" "increment" (func $increment (param i32) (result i32)))
  (func (export "answer") (result i32)
    i32.const 41
    call $increment))
