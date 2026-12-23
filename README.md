# i2p-datasets

Data lists for the I2P router in [Weaver](https://github.com/scryer-media/weaver).

## Lists

`i2p-starter-list.json` is what a new router needs to join the network:

- `sources`: HTTPS reseed hosts, each with the label of who runs it.
- `signers`: the RSA-4096 keys whose signed reseed files are accepted.
- `names`: open trackers by `.i2p` name, with their destinations.

## Releases

A release is a tag `v<number>` on a commit of `main`, numbered in order. It
holds the list and its Sigstore bundle, `i2p-starter-list.json.sigstore.json`.
The list is signed by `.github/workflows/release.yml` of this repository at
that tag:

```sh
cosign verify-blob \
  --bundle i2p-starter-list.json.sigstore.json \
  --certificate-identity https://github.com/scryer-media/i2p-datasets/.github/workflows/release.yml@refs/tags/v2 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  i2p-starter-list.json
```

The newest release is at
`https://github.com/scryer-media/i2p-datasets/releases/latest/download/i2p-starter-list.json`,
with the bundle at the same address plus `.sigstore.json`.

## Changing a list

```sh
python3 tools/check.py
python3 tools/test_check.py
```
