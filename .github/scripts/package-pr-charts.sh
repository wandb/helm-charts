#!/usr/bin/env bash
set -euo pipefail

changed=$(ct list-changed --config ct.yaml)
git_hash=$(git rev-parse --short "$GITHUB_SHA")
publish=false
for chart in $changed; do
  metadata=$(helm show chart "$chart")
  name=$(yq -er '.name' <<< "$metadata")
  version="$(yq -er '.version' <<< "$metadata")-PR${PR_NUMBER}-$git_hash"
  tag="$name-$version"

  # Updating a stack can queue two runs for the same PR merge commit.
  # Reuse a preview only if its tag, index entry and published archive agree.
  if git show-ref --verify --quiet "refs/tags/$tag"; then
    if [[ $(git rev-parse "refs/tags/$tag^{commit}") != "$GITHUB_SHA" ]]; then
      echo "Preview tag $tag points at a different commit" >&2
      exit 1
    fi
    url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/releases/download/$tag/$tag.tgz"
    digest=$(git show origin/gh-pages:index.yaml |
      NAME="$name" VERSION="$version" URL="$url" yq -er '
        .entries[strenv(NAME)][] |
        select(.version == strenv(VERSION) and .urls[0] == strenv(URL)) | .digest')
    actual=$(curl -fsSL --proto '=https' --max-time 90 "$url" | sha256sum)
    if [[ ${actual%% *} != "$digest" ]]; then
      echo "Preview archive for $tag does not match the chart index" >&2
      exit 1
    fi
    echo "Verified existing preview $tag"
    continue
  fi

  helm package --version="$version" --destination .cr-release-packages "$chart"
  publish=true
done
echo "publish=$publish" >> "$GITHUB_OUTPUT"
