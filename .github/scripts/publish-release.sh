#!/usr/bin/env bash
# Publishes the artifacts of `goreleaser release --skip=publish` as a GitHub
# release, matching what GoReleaser itself would have published.
#
# Run from the repository root, after the artifacts in dist/ are attested.
set -euo pipefail

tag="${1:?usage: publish-release.sh <tag>}"
checksums="gh-attach_checksums.txt"

# Never touch a published release: its notes may have been edited by hand.
# A draft is a leftover from a failed run and is replaced.
if draft="$(gh release view "$tag" --json isDraft --jq .isDraft 2>/dev/null)"; then
  if [ "$draft" != "true" ]; then
    echo "::error::Release $tag is already published; refusing to overwrite it."
    exit 1
  fi
  gh release delete "$tag" --yes
fi

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

# GoReleaser keeps every binary as dist/<target>/gh-attach[.exe]; the release
# asset name only exists in the metadata, so copy each file under that name.
jq -r '
  .[]
  | select(.type == "Checksum" or (.type == "Binary" and .extra.Format == "binary"))
  | [.name, .path]
  | @tsv
' dist/artifacts.json |
  while IFS=$'\t' read -r name path; do
    cp "$path" "$stage/$name"
  done

# Publish exactly the attested bytes: every staged file must be listed in the
# checksum file and match it.
(cd "$stage" && sha256sum --check --strict "$checksums")
staged="$(find "$stage" -type f | wc -l)"
listed="$(wc -l <"$stage/$checksums")"
if [ "$staged" -ne "$((listed + 1))" ]; then
  echo "::error::Staged $staged files, expected $((listed + 1)) from $checksums."
  exit 1
fi

# With assets, gh creates a draft, uploads, and only then publishes.
gh release create "$tag" "$stage"/* \
  --verify-tag \
  --title "$tag" \
  --notes-file dist/CHANGELOG.md
