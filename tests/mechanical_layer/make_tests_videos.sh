#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

cd "$(dirname "$0")"
# Ask for a path only if FFmpeg is missing and the terminal is interactive.
FFMPEG_BIN="${FFMPEG_BIN:-$(command -v ffmpeg || true)}"
if [[ -z "$FFMPEG_BIN" && -t 0 ]]; then
	read -r -p "Path to ffmpeg: " FFMPEG_BIN
fi
if [[ ! -x "$FFMPEG_BIN" ]]; then
	echo "Error: set FFMPEG_BIN to the full path of ffmpeg." >&2
	exit 1
fi

# Preserve reference movies and keep each review separate from previous runs.
mkdir -p movies
output="${1:-$(mktemp -d "$PWD/movies/review.XXXXXX")}"
status=0
for dir in test_*/; do
	dir="${dir%/}"
	[[ -f "$dir/test.py" && -f "$dir/run_video.py" ]] || continue
	# In batch mode reject stale XML if pytest failed before starting the simulation.
	first="$dir/inputXML/AgentDynamics input t=0.0.xml"
	if [[ ! -s "$first" || ( -e "$output/results.txt" && ! "$first" -nt "$output/results.txt" ) ]]; then
		echo "No current simulation frames for $dir." >&2
		status=1
		continue
	fi

	echo -e "\nRendering $dir"
	if ! MPLBACKEND=Agg uv run python "$dir/run_video.py" --ffmpeg="$FFMPEG_BIN" --output-dir="$output" ||
		[[ ! -s "$output/$dir.mov" ]]; then
		echo "Video export failed for $dir." >&2
		status=1
	fi
done

echo "Videos: $output"
exit "$status"
