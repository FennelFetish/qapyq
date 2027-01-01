# host/

Remote-inference daemon, protocol, and host-side services.

- **`protocol.py`** — length-prefixed msgpack protocol over two binary streams, service routing, message handlers, and the message loop.
- **`service_inference.py`** — worker-side inference service handlers; each command corresponds to a query on the inference process, and failures return error information in replies.
- **`imagecache.py`** — image abstraction supporting local paths or uploaded bytes, plus the remote image cache. Keeps backend behavior aligned between local and remote execution.
- **`host_window.py`** — remote host configuration window: hosts, priority, process/queue settings, model base path, SSH launch command, and command testing.
