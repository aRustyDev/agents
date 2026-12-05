(module
  (global $calls (mut i32) (i32.const 0))
  (func (export "step") (result i32)
    global.get $calls
    i32.const 1
    i32.add
    global.set $calls
    global.get $calls
    i32.const 2
    i32.eq
    if
      unreachable
    end
    global.get $calls))
