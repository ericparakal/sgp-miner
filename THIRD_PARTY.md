# Third-party software

SGP-Miner is distributed under the Apache License 2.0 (see `LICENSE` and `NOTICE`).
This package contains no third-party source code and bundles no third-party library.
It uses the following software, which you install or which is part of your system:

| Software | Used for | How SGP-Miner uses it | Licence |
|---|---|---|---|
| zlib | reading and writing `.gz` files | linked dynamically; not included | zlib licence |
| GNU C++ runtime (libstdc++, libgcc_s) | C++ standard library | linked dynamically; not included | GPL-3.0 with the GCC Runtime Library Exception |
| GNU C library (glibc) | system C library | linked dynamically; part of the operating system | LGPL-2.1-or-later |
| Python 3.12 (CPython) | interpreter and C API | required; installed separately | Python Software Foundation License |
| NetworkX | `ConceptSet.to_poset_networkx()` only | optional; installed separately | BSD-3-Clause |
| CMake, a C++20 compiler (e.g. GCC), Ninja | building from source | build tools only; not included | BSD-3-Clause; GPL-3.0 with the GCC Runtime Library Exception; Apache-2.0 |

All test data and examples in this package are synthetic and were created for SGP-Miner.
