var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// build/wasm_exec.js
(() => {
  const enosys = /* @__PURE__ */ __name(() => {
    const err = new Error("not implemented");
    err.code = "ENOSYS";
    return err;
  }, "enosys");
  if (!globalThis.fs) {
    let outputBuf = "";
    globalThis.fs = {
      constants: { O_WRONLY: -1, O_RDWR: -1, O_CREAT: -1, O_TRUNC: -1, O_APPEND: -1, O_EXCL: -1, O_DIRECTORY: -1 },
      // unused
      writeSync(fd, buf) {
        outputBuf += decoder.decode(buf);
        const nl = outputBuf.lastIndexOf("\n");
        if (nl != -1) {
          console.log(outputBuf.substring(0, nl));
          outputBuf = outputBuf.substring(nl + 1);
        }
        return buf.length;
      },
      write(fd, buf, offset, length, position, callback) {
        if (offset !== 0 || length !== buf.length || position !== null) {
          callback(enosys());
          return;
        }
        const n = this.writeSync(fd, buf);
        callback(null, n);
      },
      chmod(path, mode, callback) {
        callback(enosys());
      },
      chown(path, uid, gid, callback) {
        callback(enosys());
      },
      close(fd, callback) {
        callback(enosys());
      },
      fchmod(fd, mode, callback) {
        callback(enosys());
      },
      fchown(fd, uid, gid, callback) {
        callback(enosys());
      },
      fstat(fd, callback) {
        callback(enosys());
      },
      fsync(fd, callback) {
        callback(null);
      },
      ftruncate(fd, length, callback) {
        callback(enosys());
      },
      lchown(path, uid, gid, callback) {
        callback(enosys());
      },
      link(path, link, callback) {
        callback(enosys());
      },
      lstat(path, callback) {
        callback(enosys());
      },
      mkdir(path, perm, callback) {
        callback(enosys());
      },
      open(path, flags, mode, callback) {
        callback(enosys());
      },
      read(fd, buffer, offset, length, position, callback) {
        callback(enosys());
      },
      readdir(path, callback) {
        callback(enosys());
      },
      readlink(path, callback) {
        callback(enosys());
      },
      rename(from, to, callback) {
        callback(enosys());
      },
      rmdir(path, callback) {
        callback(enosys());
      },
      stat(path, callback) {
        callback(enosys());
      },
      symlink(path, link, callback) {
        callback(enosys());
      },
      truncate(path, length, callback) {
        callback(enosys());
      },
      unlink(path, callback) {
        callback(enosys());
      },
      utimes(path, atime, mtime, callback) {
        callback(enosys());
      }
    };
  }
  if (!globalThis.process) {
    globalThis.process = {
      getuid() {
        return -1;
      },
      getgid() {
        return -1;
      },
      geteuid() {
        return -1;
      },
      getegid() {
        return -1;
      },
      getgroups() {
        throw enosys();
      },
      pid: -1,
      ppid: -1,
      umask() {
        throw enosys();
      },
      cwd() {
        throw enosys();
      },
      chdir() {
        throw enosys();
      }
    };
  }
  if (!globalThis.crypto) {
    throw new Error("globalThis.crypto is not available, polyfill required (crypto.getRandomValues only)");
  }
  if (!globalThis.performance) {
    throw new Error("globalThis.performance is not available, polyfill required (performance.now only)");
  }
  if (!globalThis.TextEncoder) {
    throw new Error("globalThis.TextEncoder is not available, polyfill required");
  }
  if (!globalThis.TextDecoder) {
    throw new Error("globalThis.TextDecoder is not available, polyfill required");
  }
  const encoder = new TextEncoder("utf-8");
  const decoder = new TextDecoder("utf-8");
  let reinterpretBuf = new DataView(new ArrayBuffer(8));
  var logLine = [];
  const wasmExit = {};
  globalThis.Go = class {
    constructor() {
      this._callbackTimeouts = /* @__PURE__ */ new Map();
      this._nextCallbackTimeoutID = 1;
      const mem = /* @__PURE__ */ __name(() => {
        return new DataView(this._inst.exports.memory.buffer);
      }, "mem");
      const unboxValue = /* @__PURE__ */ __name((v_ref) => {
        reinterpretBuf.setBigInt64(0, v_ref, true);
        const f = reinterpretBuf.getFloat64(0, true);
        if (f === 0) {
          return void 0;
        }
        if (!isNaN(f)) {
          return f;
        }
        const id = v_ref & 0xffffffffn;
        return this._values[id];
      }, "unboxValue");
      const loadValue = /* @__PURE__ */ __name((addr) => {
        let v_ref = mem().getBigUint64(addr, true);
        return unboxValue(v_ref);
      }, "loadValue");
      const boxValue = /* @__PURE__ */ __name((v) => {
        const nanHead = 0x7FF80000n;
        if (typeof v === "number") {
          if (isNaN(v)) {
            return nanHead << 32n;
          }
          if (v === 0) {
            return nanHead << 32n | 1n;
          }
          reinterpretBuf.setFloat64(0, v, true);
          return reinterpretBuf.getBigInt64(0, true);
        }
        switch (v) {
          case void 0:
            return 0n;
          case null:
            return nanHead << 32n | 2n;
          case true:
            return nanHead << 32n | 3n;
          case false:
            return nanHead << 32n | 4n;
        }
        let id = this._ids.get(v);
        if (id === void 0) {
          id = this._idPool.pop();
          if (id === void 0) {
            id = BigInt(this._values.length);
          }
          this._values[id] = v;
          this._goRefCounts[id] = 0;
          this._ids.set(v, id);
        }
        this._goRefCounts[id]++;
        let typeFlag = 1n;
        switch (typeof v) {
          case "string":
            typeFlag = 2n;
            break;
          case "symbol":
            typeFlag = 3n;
            break;
          case "function":
            typeFlag = 4n;
            break;
        }
        return id | (nanHead | typeFlag) << 32n;
      }, "boxValue");
      const storeValue = /* @__PURE__ */ __name((addr, v) => {
        let v_ref = boxValue(v);
        mem().setBigUint64(addr, v_ref, true);
      }, "storeValue");
      const loadSlice = /* @__PURE__ */ __name((array, len, cap) => {
        return new Uint8Array(this._inst.exports.memory.buffer, array, len);
      }, "loadSlice");
      const loadSliceOfValues = /* @__PURE__ */ __name((array, len, cap) => {
        const a = new Array(len);
        for (let i = 0; i < len; i++) {
          a[i] = loadValue(array + i * 8);
        }
        return a;
      }, "loadSliceOfValues");
      const loadString = /* @__PURE__ */ __name((ptr, len) => {
        return decoder.decode(new DataView(this._inst.exports.memory.buffer, ptr, len));
      }, "loadString");
      const wasi_EBADF = 8;
      const wasi_ENOSYS = 52;
      this.importObject = {
        wasi_snapshot_preview1: {
          // https://github.com/WebAssembly/WASI/blob/snapshot-01/phases/snapshot/docs.md
          fd_write: /* @__PURE__ */ __name(function(fd, iovs_ptr, iovs_len, nwritten_ptr) {
            iovs_ptr >>>= 0;
            iovs_len >>>= 0;
            nwritten_ptr >>>= 0;
            let nwritten = 0;
            if (fd == 1) {
              for (let iovs_i = 0; iovs_i < iovs_len; iovs_i++) {
                let iov_ptr = iovs_ptr + iovs_i * 8;
                let ptr = mem().getUint32(iov_ptr + 0, true);
                let len = mem().getUint32(iov_ptr + 4, true);
                nwritten += len;
                for (let i = 0; i < len; i++) {
                  let c = mem().getUint8(ptr + i);
                  if (c == 13) {
                  } else if (c == 10) {
                    let line = decoder.decode(new Uint8Array(logLine));
                    logLine = [];
                    console.log(line);
                  } else {
                    logLine.push(c);
                  }
                }
              }
            } else {
              console.error("invalid file descriptor:", fd);
            }
            mem().setUint32(nwritten_ptr, nwritten, true);
            return 0;
          }, "fd_write"),
          fd_read: /* @__PURE__ */ __name(() => wasi_ENOSYS, "fd_read"),
          fd_close: /* @__PURE__ */ __name(() => wasi_ENOSYS, "fd_close"),
          fd_fdstat_get: /* @__PURE__ */ __name(() => wasi_ENOSYS, "fd_fdstat_get"),
          fd_prestat_get: /* @__PURE__ */ __name(() => wasi_EBADF, "fd_prestat_get"),
          // wasi-libc relies on this errno value
          fd_prestat_dir_name: /* @__PURE__ */ __name(() => wasi_ENOSYS, "fd_prestat_dir_name"),
          fd_seek: /* @__PURE__ */ __name(() => wasi_ENOSYS, "fd_seek"),
          path_open: /* @__PURE__ */ __name(() => wasi_ENOSYS, "path_open"),
          proc_exit: /* @__PURE__ */ __name((code) => {
            this.exited = true;
            this.exitCode = code;
            this._resolveExitPromise();
            throw wasmExit;
          }, "proc_exit"),
          random_get: /* @__PURE__ */ __name((bufPtr, bufLen) => {
            bufPtr >>>= 0;
            bufLen >>>= 0;
            crypto.getRandomValues(loadSlice(bufPtr, bufLen));
            return 0;
          }, "random_get")
        },
        gojs: {
          // func ticks() int64
          "runtime.ticks": /* @__PURE__ */ __name(() => {
            return BigInt(Math.floor(performance.now() * 1e6));
          }, "runtime.ticks"),
          "runtime.walltime": /* @__PURE__ */ __name(() => BigInt(Date.now()) * 1000000n, "runtime.walltime"),
          // func getRandomData(r []byte)
          "runtime.getRandomData": /* @__PURE__ */ __name((slice_ptr, slice_len, slice_cap) => {
            slice_ptr >>>= 0;
            slice_len >>>= 0;
            crypto.getRandomValues(loadSlice(slice_ptr, slice_len, slice_cap));
          }, "runtime.getRandomData"),
          // func sleepTicks(timeout int64)
          "runtime.sleepTicks": /* @__PURE__ */ __name((timeout) => {
            const ms = Math.ceil(Number(timeout) / 1e6);
            const due = performance.now() + ms;
            if (this._scheduledWakeup !== void 0) {
              if (this._scheduledWakeupDue <= due) return;
              clearTimeout(this._scheduledWakeup);
            }
            this._scheduledWakeupDue = due;
            this._scheduledWakeup = setTimeout(() => {
              this._scheduledWakeup = void 0;
              if (this.exited) return;
              try {
                this._inst.exports.go_scheduler();
              } catch (e) {
                if (e !== wasmExit) throw e;
              }
            }, ms);
          }, "runtime.sleepTicks"),
          // func finalizeRef(v ref)
          "syscall/js.finalizeRef": /* @__PURE__ */ __name((v_ref) => {
            const id = v_ref & 0xffffffffn;
            if (this._goRefCounts?.[id] !== void 0) {
              this._goRefCounts[id]--;
              if (this._goRefCounts[id] === 0) {
                const v = this._values[id];
                this._values[id] = null;
                this._ids.delete(v);
                this._idPool.push(id);
              }
            } else {
              console.error("syscall/js.finalizeRef: unknown id", id);
            }
          }, "syscall/js.finalizeRef"),
          // func stringVal(value string) ref
          "syscall/js.stringVal": /* @__PURE__ */ __name((value_ptr, value_len) => {
            value_ptr >>>= 0;
            value_len >>>= 0;
            const s = loadString(value_ptr, value_len);
            return boxValue(s);
          }, "syscall/js.stringVal"),
          // func valueGet(v ref, p string) ref
          "syscall/js.valueGet": /* @__PURE__ */ __name((v_ref, p_ptr, p_len) => {
            p_ptr >>>= 0;
            p_len >>>= 0;
            let prop = loadString(p_ptr, p_len);
            let v = unboxValue(v_ref);
            let result = Reflect.get(v, prop);
            return boxValue(result);
          }, "syscall/js.valueGet"),
          // func valueSet(v ref, p string, x ref)
          "syscall/js.valueSet": /* @__PURE__ */ __name((v_ref, p_ptr, p_len, x_ref) => {
            p_ptr >>>= 0;
            p_len >>>= 0;
            const v = unboxValue(v_ref);
            const p = loadString(p_ptr, p_len);
            const x = unboxValue(x_ref);
            Reflect.set(v, p, x);
          }, "syscall/js.valueSet"),
          // func valueDelete(v ref, p string)
          "syscall/js.valueDelete": /* @__PURE__ */ __name((v_ref, p_ptr, p_len) => {
            p_ptr >>>= 0;
            p_len >>>= 0;
            const v = unboxValue(v_ref);
            const p = loadString(p_ptr, p_len);
            Reflect.deleteProperty(v, p);
          }, "syscall/js.valueDelete"),
          // func valueIndex(v ref, i int) ref
          "syscall/js.valueIndex": /* @__PURE__ */ __name((v_ref, i) => {
            return boxValue(Reflect.get(unboxValue(v_ref), i));
          }, "syscall/js.valueIndex"),
          // valueSetIndex(v ref, i int, x ref)
          "syscall/js.valueSetIndex": /* @__PURE__ */ __name((v_ref, i, x_ref) => {
            Reflect.set(unboxValue(v_ref), i, unboxValue(x_ref));
          }, "syscall/js.valueSetIndex"),
          // func valueCall(v ref, m string, args []ref) (ref, bool)
          "syscall/js.valueCall": /* @__PURE__ */ __name((ret_addr, v_ref, m_ptr, m_len, args_ptr, args_len, args_cap) => {
            ret_addr >>>= 0;
            m_ptr >>>= 0;
            m_len >>>= 0;
            args_ptr >>>= 0;
            args_len >>>= 0;
            const v = unboxValue(v_ref);
            const name = loadString(m_ptr, m_len);
            const args = loadSliceOfValues(args_ptr, args_len, args_cap);
            try {
              const m = Reflect.get(v, name);
              storeValue(ret_addr, Reflect.apply(m, v, args));
              mem().setUint8(ret_addr + 8, 1);
            } catch (err) {
              storeValue(ret_addr, err);
              mem().setUint8(ret_addr + 8, 0);
            }
          }, "syscall/js.valueCall"),
          // func valueInvoke(v ref, args []ref) (ref, bool)
          "syscall/js.valueInvoke": /* @__PURE__ */ __name((ret_addr, v_ref, args_ptr, args_len, args_cap) => {
            ret_addr >>>= 0;
            args_ptr >>>= 0;
            args_len >>>= 0;
            try {
              const v = unboxValue(v_ref);
              const args = loadSliceOfValues(args_ptr, args_len, args_cap);
              storeValue(ret_addr, Reflect.apply(v, void 0, args));
              mem().setUint8(ret_addr + 8, 1);
            } catch (err) {
              storeValue(ret_addr, err);
              mem().setUint8(ret_addr + 8, 0);
            }
          }, "syscall/js.valueInvoke"),
          // func valueNew(v ref, args []ref) (ref, bool)
          "syscall/js.valueNew": /* @__PURE__ */ __name((ret_addr, v_ref, args_ptr, args_len, args_cap) => {
            ret_addr >>>= 0;
            args_ptr >>>= 0;
            args_len >>>= 0;
            const v = unboxValue(v_ref);
            const args = loadSliceOfValues(args_ptr, args_len, args_cap);
            try {
              storeValue(ret_addr, Reflect.construct(v, args));
              mem().setUint8(ret_addr + 8, 1);
            } catch (err) {
              storeValue(ret_addr, err);
              mem().setUint8(ret_addr + 8, 0);
            }
          }, "syscall/js.valueNew"),
          // func valueLength(v ref) int
          "syscall/js.valueLength": /* @__PURE__ */ __name((v_ref) => {
            return unboxValue(v_ref).length;
          }, "syscall/js.valueLength"),
          // valuePrepareString(v ref) (ref, int)
          "syscall/js.valuePrepareString": /* @__PURE__ */ __name((ret_addr, v_ref) => {
            ret_addr >>>= 0;
            const s = String(unboxValue(v_ref));
            const str = encoder.encode(s);
            storeValue(ret_addr, str);
            mem().setInt32(ret_addr + 8, str.length, true);
          }, "syscall/js.valuePrepareString"),
          // valueLoadString(v ref, b []byte)
          "syscall/js.valueLoadString": /* @__PURE__ */ __name((v_ref, slice_ptr, slice_len, slice_cap) => {
            slice_ptr >>>= 0;
            slice_len >>>= 0;
            const str = unboxValue(v_ref);
            loadSlice(slice_ptr, slice_len, slice_cap).set(str);
          }, "syscall/js.valueLoadString"),
          // func valueInstanceOf(v ref, t ref) bool
          "syscall/js.valueInstanceOf": /* @__PURE__ */ __name((v_ref, t_ref) => {
            return unboxValue(v_ref) instanceof unboxValue(t_ref);
          }, "syscall/js.valueInstanceOf"),
          // func copyBytesToGo(dst []byte, src ref) (int, bool)
          "syscall/js.copyBytesToGo": /* @__PURE__ */ __name((ret_addr, dest_addr, dest_len, dest_cap, src_ref) => {
            ret_addr >>>= 0;
            dest_addr >>>= 0;
            dest_len >>>= 0;
            let num_bytes_copied_addr = ret_addr;
            let returned_status_addr = ret_addr + 4;
            const dst = loadSlice(dest_addr, dest_len);
            const src = unboxValue(src_ref);
            if (!(src instanceof Uint8Array || src instanceof Uint8ClampedArray)) {
              mem().setUint8(returned_status_addr, 0);
              return;
            }
            const toCopy = src.subarray(0, dst.length);
            dst.set(toCopy);
            mem().setUint32(num_bytes_copied_addr, toCopy.length, true);
            mem().setUint8(returned_status_addr, 1);
          }, "syscall/js.copyBytesToGo"),
          // copyBytesToJS(dst ref, src []byte) (int, bool)
          // Originally copied from upstream Go project, then modified:
          //   https://github.com/golang/go/blob/3f995c3f3b43033013013e6c7ccc93a9b1411ca9/misc/wasm/wasm_exec.js#L404-L416
          "syscall/js.copyBytesToJS": /* @__PURE__ */ __name((ret_addr, dst_ref, src_addr, src_len, src_cap) => {
            ret_addr >>>= 0;
            src_addr >>>= 0;
            src_len >>>= 0;
            let num_bytes_copied_addr = ret_addr;
            let returned_status_addr = ret_addr + 4;
            const dst = unboxValue(dst_ref);
            const src = loadSlice(src_addr, src_len);
            if (!(dst instanceof Uint8Array || dst instanceof Uint8ClampedArray)) {
              mem().setUint8(returned_status_addr, 0);
              return;
            }
            const toCopy = src.subarray(0, dst.length);
            dst.set(toCopy);
            mem().setUint32(num_bytes_copied_addr, toCopy.length, true);
            mem().setUint8(returned_status_addr, 1);
          }, "syscall/js.copyBytesToJS")
        }
      };
      this.importObject.env = this.importObject.gojs;
    }
    async run(instance) {
      this._inst = instance;
      this._values = [
        // JS values that Go currently has references to, indexed by reference id
        NaN,
        0,
        null,
        true,
        false,
        globalThis,
        this
      ];
      this._goRefCounts = [];
      this._ids = /* @__PURE__ */ new Map();
      this._idPool = [];
      this.exited = false;
      if (this._scheduledWakeup !== void 0) {
        clearTimeout(this._scheduledWakeup);
        this._scheduledWakeup = void 0;
      }
      this.exitCode = 0;
      this._pendingEvent = null;
      if (this._inst.exports._start) {
        let exitPromise = new Promise((resolve, reject) => {
          this._resolveExitPromise = resolve;
        });
        try {
          this._inst.exports._start();
        } catch (e) {
          if (e !== wasmExit) throw e;
        }
        await exitPromise;
        return this.exitCode;
      } else {
        this._inst.exports._initialize();
      }
    }
    _resume() {
      if (this.exited) {
        throw new Error("Go program has already exited");
      }
      try {
        this._inst.exports.resume();
      } catch (e) {
        if (e !== wasmExit) throw e;
      }
      if (this.exited) {
        this._resolveExitPromise();
      }
    }
    _makeFuncWrapper(id) {
      const go = this;
      return function() {
        const event = { id, this: this, args: arguments };
        go._pendingEvent = event;
        go._resume();
        return event.result;
      };
    }
  };
})();

// worker.ts
import module from "./03c2712d43a3b9c31534f769364241109f2e1e96-main.wasm";
var worker_default = {
  async fetch() {
    const go = new Go();
    const instance = await WebAssembly.instantiate(module, go.importObject);
    await go.run(instance);
    const { add } = instance.exports;
    return new Response(String(add(19, 23)));
  }
};
export {
  worker_default as default
};
//# sourceMappingURL=worker.js.map
