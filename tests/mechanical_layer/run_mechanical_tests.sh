#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

if [[ $# -gt 1 || ( $# -eq 1 && ${1:-} != --videos ) ]]; then
	echo "Usage: $0 [--videos]" >&2
	exit 2
fi

# Resolve paths relative to this script, even when run from the repository root.
cd "$(dirname "$0")"
build_dir="$PWD/../../src/mechanical_layer/build"
# Detect the native extension on macOS and Linux.
os="$(uname -s)"

# Check the native CMake library before launching any tests.
case "$os" in
Linux)
	library="libCrowdMechanics.so"
	alternate="libCrowdMechanics.dylib"
	;;
Darwin)
	library="libCrowdMechanics.dylib"
	alternate="libCrowdMechanics.so"
	;;
*)
	echo "Unsupported operating system: $os" >&2
	exit 1
	;;
esac

if [[ ! -f "$build_dir/$library" ]]; then
	echo "Missing $os library: $build_dir/$library" >&2
	exit 1
fi
echo "Using $library on $os"

# Create an alias only if a driver requests the other name.
link="$build_dir/$alternate"
cleanup() {
	if [[ -L "$link" && "$(readlink "$link")" == "$library" ]]; then
		unlink "$link"
	fi
}

if grep -Fq "$alternate" test_*/run_simulation.py </dev/null && [[ ! "$link" -ef "$build_dir/$library" ]]; then
	if [[ -e "$link" || -L "$link" ]]; then
		echo "Cannot create temporary alias: $link already exists." >&2
		exit 1
	fi
	ln -s "$library" "$link"
	trap cleanup EXIT
fi

# Keep running after failed assertions. A failing suite must still fail CI.
if [[ ${1:-} == --videos ]]; then
	mkdir -p movies
	review="$(mktemp -d "$PWD/movies/review.XXXXXX")"
	# Keep the report timestamp unchanged until the renderer has checked the input frames.
	printf 'Mechanical tests run on %s at %s\n' "$os" "$(date -u '+%Y-%m-%d %H:%M:%S UTC')" >"$review/results.txt"
fi

status=0
summary=()
# Process each immediate test subdirectory in its own working directory.
for dir in test_*/; do
	dir="${dir%/}"
	if [[ ! -f "$dir/test.py" ]]; then
		# Ignore leftover directories, but report incomplete simulations.
		if [[ -f "$dir/run_simulation.py" || -f "$dir/run_video.py" ]]; then
			summary+=("ERROR $dir (missing test.py)")
			status=1
		fi
		continue
	fi
	echo -e "\nProcessing directory: $dir"
	if (cd "$dir" && uv run python -m pytest ./test.py -v); then
		summary+=("PASS  $dir")
	else
		code=$?
		[[ $code -ne 2 && $code -ne 130 ]] || exit "$code"
		summary+=("FAIL  $dir (exit $code)")
		status=1
	fi
done

if [[ ${#summary[@]} -eq 0 ]]; then
	echo "No mechanical scenarios found." >&2
	exit 1
fi
if [[ ${1:-} == --videos ]]; then
	./make_tests_videos.sh "$review" || status=1
	printf '%s\n' "${summary[@]}" >>"$review/results.txt"
fi

printf '\nMechanical tests\n'
printf '%s\n' "${summary[@]}"
exit "$status"
