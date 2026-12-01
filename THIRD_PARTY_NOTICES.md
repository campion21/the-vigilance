# Third-party notices

The Vigilance's original text, generator, styles and scripts are offered under
CC0 as stated in the site footer. Third-party data, names and source documents
remain subject to their own terms. No third-party endorsement is implied.

## GraphSense Public TagPacks

- Project: https://github.com/graphsense/graphsense-tagpacks
- Pinned commit used by `data/tags.json`:
  `507756d2a8ad0a60d148ee2fe56bf559a747f250`
- License: MIT, https://github.com/graphsense/graphsense-tagpacks/blob/507756d2a8ad0a60d148ee2fe56bf559a747f250/LICENSE
- Changes: eight Bitcoin address tags were selected from three TagPacks; fields
  were flattened, pack/file hashes and review metadata were added, and a
  `conflict` flag was derived. No ownership conclusion was added.

The selected packs are `packs/demo.yaml`,
`packs/exchange-wallets-bitfinexcom.yaml`, and
`packs/exchange-wallets-kucoin.yaml`. Each tag retains its primary source URL,
TagPack `lastmod`, and pinned pack URL. A tag is an address-associated claim,
not proof of UTXO ownership or identity.

```
MIT License

Copyright (c) 2022 Iknaio Cryptoasset Analytics GmbH
Copyright (c) 2018-2022 AIT Austrian Institute of Technology

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Bitview

- Service and data: https://bitview.space/
- Terms: https://bitview.space/terms/
- Privacy: https://bitview.space/privacy/
- Data license stated by the operator: Creative Commons Attribution 4.0
  International, https://creativecommons.org/licenses/by/4.0/
- Use here: the visitor deliberately requests `/api/utxo-set`; the page displays
  reported aggregate fields and derives a table of the largest creation-height
  rows. It does not republish the full origins arrays. Those derived displays
  are changes from the original response. The code of this site does not include
  Bitview software.

Attribution: **Bitview (bitview.space), CC BY 4.0**. The live section of
`bitcoin.html` repeats this attribution and the change notice.

## mempool.space and mempool research

The historical table cites the mempool open-source project's
[UTXO Set Report](https://research.mempool.space/utxo-set-report/) and transcribes
its published size-table counts and whole-BTC values. The optional chain-tip
button uses the public `https://mempool.space/api/blocks/tip/height` endpoint.
See https://mempool.space/terms-of-service and
https://mempool.space/privacy-policy. No mempool software is bundled here.

## OFAC and other linked providers

OFAC data formats and the Sanctions List Service are linked as official
screening references; this site does not bundle an OFAC dataset or claim a live
screening result. Tool names, logos and documentation belong to their respective
owners. The library links to primary and secondary sources with individual
provenance notes.
