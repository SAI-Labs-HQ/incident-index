# cellhost

Runs customer functions as WebAssembly guests inside one process. Guests share a fixed pool of memory slots: when a
function finishes, its slot goes to the next one. Built on wasmtime's pooling allocator.

    bin/cellhost run vat-check 3      # run one function
    bin/cellhost --version

`bin/cellhost` comes from CI, there is no Rust toolchain on this machine. Guest sources are in `guests/src`.
The isolation soak for the pool is in `soak/`.
