# Gentuix release procedure

The official source and release channel is [vpui/Gentuix](https://github.com/vpui/Gentuix). GitHub Actions runs the Linux build, the model and reference worker tests, and the GTK suite, then rebuilds the binary and source packages from the generated source archive for a byte-for-byte comparison. A VM qualification uses the exact candidate packages on official Minimal and LiveGUI. [Bootstrap format and usage](bootstrap.md)

## Trust and inputs

Maintain the release signing key outside CI. Commit only the reviewed production public key at `data/bootstrap/gentuix-release.gpg` and its full uppercase primary fingerprint at `data/bootstrap/gentuix-release.fingerprint`. Share the fingerprint through an established project channel. The local laboratory keys are reserved for QA and cannot be selected by the staging script.

Start from a fresh checkout of the intended release commit with green CI. Generate the runtime recipe from a locally verified, signed Gentoo source image and qualify fetching its ranges while the official mirrors carry that image. Prepare notes with the tested image versions, hardware assumptions, known limits and any upgrades users need to perform. [Compact build](minimal-compact.md) · [Third-party materials](../THIRD_PARTY.md)

```sh
make -j2 check check-reference check-ui
sh tools/stage-github-release.sh dist/github-release "$RELEASE_NOTES" build/minimal-recipe
```

Check the pinned inputs before staging. The command reports builds that the mirrors no longer carry and builds older than 28 days. Mirrors keep dated builds for about six weeks, so a release with an aging pin can stop working before its manifest expires. Keep local copies of the pinned stage3 archives, their DIGESTS and the LiveGUI ISO. The weekly `Gentoo inputs` workflow repeats the check for the stage3 archives and the kernel. The LiveGUI image is checked only when you pass the recipe.

```sh
python3 tools/check-pins.py --recipe build/minimal-recipe/runtime.json
```

The staging script builds from an export of the exact Git commit and uses the versioned download URL for this repository. It creates the binary bundles, the corresponding Gentuix source archive, the bootstrap and its command, its signed manifest, the commit identifier, the release notes and signed SHA-256 sums covering the staged assets. It verifies those sums and their signature before moving them to the output directory.

If the compact runtime is still awaiting redistribution review, pass `--livegui-only` as the third argument to stage a LiveGUI development preview. State the scope in the release notes. The signed manifest then lists the LiveGUI package, and the bootstrap reports that this version has no Minimal package.

## Publication and download qualification

For the current development series, create a draft pre-release from the verified tag. The GitHub CLI uses the publisher's authenticated account for this step.

```sh
tag="v$(cat VERSION)"
gh release create "$tag" dist/github-release/* \
    --repo vpui/Gentuix --verify-tag --draft --prerelease \
    --title "Gentuix $tag" --notes-file dist/github-release/RELEASE-NOTES.md
```

Review the draft before publishing. In clean amd64 guests, boot the official Minimal and LiveGUI images and execute the generated command from `command.txt` against the published assets. Check that the release and publisher identity match, Minimal opens the wizard through the compact runtime and LiveGUI uses the existing desktop. For a LiveGUI preview also confirm the explicit refusal on Minimal. Verify a local cached launch and refusal of a changed signed manifest. Record the tag, hashes, ISO versions and results. Add the public command to the README once the downloads and starts pass on both official images. [GitHub CLI release options](https://cli.github.com/manual/gh_release_create)

Qualify installation separately by starting from an empty dedicated VM disk, confirming the plan in GTK, detaching the ISO and logging in from the installed disk. The optional offline ISO needs its own disconnected installation test for each declared profile. Compatibility and stability claims apply to the tested configurations.
