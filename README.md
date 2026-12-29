# i2p-datasets

Data lists for the I2P router in [Weaver](https://github.com/scryer-media/weaver).

## Lists

`i2p-starter-list.json` is what a new router needs to join the network:

- `sources`: HTTPS reseed hosts, each with the label of who runs it.
- `signers`: the RSA-4096 keys whose signed reseed files are accepted.
- `names`: open trackers by `.i2p` name, with their destinations.

`i2p-address-book.json` maps `.i2p` names to addresses. It is not kept in the
repository: each release builds it from the I2P name registry, `reg.i2p`, at
`http://shx5vqsw7usdaunyzr2qmes2fq37oumybpudrd4jjj4e4vk4uusa.b32.i2p/export/hosts.txt`.

```json
{"version":1,"names":[{"name":"example.i2p","b32":"<52 characters>"}]}
```

- `name`: a lowercase `.i2p` name, never a `.b32.i2p` name. Names are sorted and
  appear once.
- `b32`: the SHA-256 of the destination in lowercase base32 without padding. With
  `.b32.i2p` added it is the address of the site.

The book holds 500 to 100,000 names and at most 16 MiB.

## Releases

A release is a tag `v<number>` on a commit of `main`, numbered in order. It
holds these files for each list, shown here for the starter list:

- `i2p-starter-list.json`: the list.
- `i2p-starter-list.json.zst`: the same JSON, minified and compressed with zstd.
- `i2p-starter-list.json.sigstore.json` and
  `i2p-starter-list.json.zst.sigstore.json`: the Sigstore bundle of each file.

Every file is signed by `.github/workflows/release.yml` of this repository at
that tag:

```sh
cosign verify-blob \
  --bundle i2p-starter-list.json.sigstore.json \
  --certificate-identity https://github.com/scryer-media/i2p-datasets/.github/workflows/release.yml@refs/tags/v2 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  i2p-starter-list.json
```

The newest starter list is at
`https://github.com/scryer-media/i2p-datasets/releases/latest/download/i2p-starter-list.json`,
with the bundle at the same address plus `.sigstore.json`. The other files are
at the same address under their own names.

## Changing a list

```sh
python3 tools/check.py
python3 tools/test_check.py
```

`tools/address_book.py` builds the address book from a local `hosts.txt` file of
`name=destination` lines. It skips lines it cannot use and prints how many:

```sh
python3 tools/address_book.py hosts.txt
python3 tools/check.py i2p-address-book.json
```
