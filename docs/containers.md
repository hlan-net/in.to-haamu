# Container build design

The local stdio profile launches TOs as independent child processes; it does not depend on container networking. For the initial experiment the combined image is the reproducible deployment unit, carrying the independent runnable components side by side. Merely providing two separate service images is not sufficient to connect them using stdio, which requires a local process attachment or explicit generic launch/transport profile.

Build and run the combined demo from the repository root:

```sh
docker build --target demo -t ghcr.io/hlan-net/in.to-haamu/demo:0.1.0 .
docker run --rm --network none ghcr.io/hlan-net/in.to-haamu/demo:0.1.0
```

The local demo does not need a model endpoint, network or host Docker socket. Build separate images for experimentation with independently runnable components:

```sh
docker build --target in -t ghcr.io/hlan-net/in.to-haamu/in:0.1.0 .
docker build --target to-sens -t ghcr.io/hlan-net/in.to-haamu/to-sens:0.1.0 .
docker build --target to-limb -t ghcr.io/hlan-net/in.to-haamu/to-limb:0.1.0 .
docker build --target sandbox -t ghcr.io/hlan-net/in.to-haamu/sandbox:0.1.0 .
```

The standalone IN target contains no TO or simulator code. A deployment needs a separately configured generic process attachment (e.g. launching an enrolled TO executable in the same execution environment) or a future appropriate network/non-IP transport implementation. The TO targets accept `--state` for an existing simulator database; standard input/output must remain attached with no TTY. They must share simulator state through an operator-managed volume if used separately with this particular sandbox. Do not mount the host container engine socket in the IN.

The commands define intended GHCR tags, not published images. No upload or change to repository/package visibility is performed. Container runtime was unavailable in the initial implementation environment; builds and image runs must still be verified, including on the intended ARM64 deployment. The direct application dependencies are pinned; transitive dependencies, base image digest and supply-chain/release validation remain work before a public publication.
