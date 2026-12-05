(module
  (@custom "contract.fixture" "bytes-v1")
  (memory $memory 1 2)
  (func $initialize
    (i32.store (i32.const 0) (i32.const 1)))
  (start $initialize)
  (func $answer (export "answer") (param $input i32) (result i32)
    (i32.add
      (i32.add (local.get $input) (i32.load (i32.const 0)))
      (i32.add (i32.const 1) (i32.const 0)))))
