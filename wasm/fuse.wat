;; fuse.wat — a dependency-free WebAssembly mirror of sensorium/fast_fusion.c.
;;
;; The native build uses the C source. This module exists so the browser replay
;; engine has a checked-in artifact even on a machine without Emscripten; CI
;; rebuilds site/fast_fusion.wasm from the C source with emcc and the ABI is
;; identical (exported memory + u2030_fuse). Keep the operation order in sync
;; with fusion.py and fast_fusion.c: clamping, inverse-variance weighting,
;; weighted mean, variance reciprocal, mask OR.
(module
  (memory (export "memory") 1)

  (func (export "u2030_fuse")
    (param $values i32)
    (param $variances i32)
    (param $masks i32)
    (param $count i32)
    (param $out_value i32)
    (param $out_variance i32)
    (param $out_mask i32)
    (result i32)
    (local $index i32)
    (local $total_weight f64)
    (local $weighted f64)
    (local $mask i32)
    (local $value f64)
    (local $variance f64)
    (local $weight f64)
    (local $result f64)

    ;; count < 0 is invalid
    (if (i32.lt_s (local.get $count) (i32.const 0))
      (then (return (i32.const -1))))

    ;; Empty input returns the same prior as the Python reference.
    (if (i32.eqz (local.get $count))
      (then
        (f64.store (local.get $out_value) (f64.const 0.5))
        (f64.store (local.get $out_variance) (f64.const 0.25))
        (i32.store (local.get $out_mask) (i32.const 0))
        (return (i32.const 0))))

    (local.set $total_weight (f64.const 0))
    (local.set $weighted (f64.const 0))
    (local.set $mask (i32.const 0))
    (local.set $index (i32.const 0))

    (block $done
      (loop $loop
        (br_if $done
          (i32.ge_s (local.get $index) (local.get $count)))

        ;; value = clamp(values[index], 0, 1)
        (local.set $value
          (f64.load
            (i32.add
              (local.get $values)
              (i32.mul (local.get $index) (i32.const 8)))))
        (if (f64.lt (local.get $value) (f64.const 0))
          (then (local.set $value (f64.const 0))))
        (if (f64.gt (local.get $value) (f64.const 1))
          (then (local.set $value (f64.const 1))))

        ;; variance = clamp(variances[index], 0, 0.25)
        (local.set $variance
          (f64.load
            (i32.add
              (local.get $variances)
              (i32.mul (local.get $index) (i32.const 8)))))
        (if (f64.lt (local.get $variance) (f64.const 0))
          (then (local.set $variance (f64.const 0))))
        (if (f64.gt (local.get $variance) (f64.const 0.25))
          (then (local.set $variance (f64.const 0.25))))

        ;; weight = 1 / (variance + 1e-9)
        (local.set $weight
          (f64.div
            (f64.const 1)
            (f64.add (local.get $variance) (f64.const 0.000000001))))

        (local.set $total_weight
          (f64.add (local.get $total_weight) (local.get $weight)))
        (local.set $weighted
          (f64.add
            (local.get $weighted)
            (f64.mul (local.get $value) (local.get $weight))))

        (local.set $mask
          (i32.or
            (local.get $mask)
            (i32.load
              (i32.add
                (local.get $masks)
                (i32.mul (local.get $index) (i32.const 4))))))

        (local.set $index
          (i32.add (local.get $index) (i32.const 1)))
        (br $loop)
      )
    )

    ;; value = clamp(weighted / total_weight, 0, 1)
    (local.set $result
      (f64.div (local.get $weighted) (local.get $total_weight)))
    (if (f64.lt (local.get $result) (f64.const 0))
      (then (local.set $result (f64.const 0))))
    (if (f64.gt (local.get $result) (f64.const 1))
      (then (local.set $result (f64.const 1))))
    (f64.store (local.get $out_value) (local.get $result))

    ;; variance = clamp(1 / total_weight, 0, 0.25)
    (local.set $result
      (f64.div (f64.const 1) (local.get $total_weight)))
    (if (f64.lt (local.get $result) (f64.const 0))
      (then (local.set $result (f64.const 0))))
    (if (f64.gt (local.get $result) (f64.const 0.25))
      (then (local.set $result (f64.const 0.25))))
    (f64.store (local.get $out_variance) (local.get $result))

    (i32.store (local.get $out_mask) (local.get $mask))
    (i32.const 0)
  )
)
