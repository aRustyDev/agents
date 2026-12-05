(module
  (import "example:math/arithmetic@0.1.0" "double" (func $double (param i32) (result i32)))
  (func (export "answer") (param i32) (result i32)
    local.get 0
    call $double
    i32.const 2
    i32.add))
