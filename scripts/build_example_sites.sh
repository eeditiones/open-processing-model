#!/usr/bin/env bash
# Builds, for each example project, its chunked website (`opm chunk`), two
# PDFs of one of its documents (`opm transform -t typst` and `-t latex`) and,
# where the example has an EPUB setup, an EPUB of the same document
# (`opm transform -t epub`), and drops them into docs/samples/<example>/,
# where the documentation build copies them verbatim: the sites end up served
# at /samples/<example>/, the files at /samples/<example>/<example>-typst.pdf,
# -latex.pdf and <example>.epub, all linked from getting-started/examples.md.
#
# The PDFs need `typst` and a LaTeX engine (lualatex or tectonic) on PATH;
# pass --no-pdf to skip them. EPUBs need no external tools; --no-epub skips
# them.
#
# The output is generated, not tracked — .gitignore excludes /docs/samples/.
# Run this before `zensical build`/`zensical serve` if you want the samples
# locally; the docs workflow runs it on every deployment.
#
# Usage: ./scripts/build_example_sites.sh [--no-pdf] [--no-epub] [example ...]
#   With no names, builds every example below. Pass one or more names
#   (docbook, escher, jats, monograph, serafin, shakespeare) for a subset.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_ROOT="$ROOT/docs/samples"

# example name -> what `opm chunk` gets, relative to examples/<example>/.
# (A case statement: the bash shipped with macOS has no associative arrays.)
example_inputs() {
    case "$1" in
        docbook)     echo "data/doc" ;;
        escher)      echo "data/letters" ;;
        jats)        echo "data/article" ;;
        monograph)   echo "data/47009.xml" ;;
        serafin)     echo "data/letters" ;;
        shakespeare) echo "data/F-ado.xml" ;;
        *)           return 1 ;;
    esac
}

# example name -> the document the PDFs are made of.
example_document() {
    case "$1" in
        docbook)     echo "data/doc/quickstart.xml" ;;
        escher)      echo "data/letters/K_0096.xml" ;;
        jats)        echo "data/article/hertziana-digital-editions.xml" ;;
        monograph)   echo "data/47009.xml" ;;
        serafin)     echo "data/letters/serafin01.xml" ;;
        shakespeare) echo "data/F-ado.xml" ;;
        *)           return 1 ;;
    esac
}
ALL_EXAMPLES="docbook escher jats monograph serafin shakespeare"

# Examples whose opm.toml has a [transform.epub] setup worth publishing.
EPUB_EXAMPLES=" docbook monograph serafin shakespeare "

pdf=1
epub=1
examples=()
for arg in "$@"; do
    case "$arg" in
        --no-pdf)  pdf=0 ;;
        --no-epub) epub=0 ;;
        *)        examples+=("$arg") ;;
    esac
done
if [ ${#examples[@]} -eq 0 ]; then
    examples=($ALL_EXAMPLES)
fi

for example in "${examples[@]}"; do
    input="$(example_inputs "$example")" || {
        echo "error: unknown example '$example' (expected one of: $ALL_EXAMPLES)" >&2
        exit 1
    }
    out="$OUT_ROOT/$example"
    echo "Building the $example site into $out/"
    # From the example's folder, so its opm.toml and relative paths apply.
    (cd "$ROOT/examples/$example" && \
        uv run --project "$ROOT" opm chunk "$input" -o "$out" --force)

    if [ "$pdf" -eq 1 ]; then
        document="$(example_document "$example")"
        for format in typst latex; do
            echo "Building $out/$example-$format.pdf"
            (cd "$ROOT/examples/$example" && \
                uv run --project "$ROOT" opm transform "$document" -t "$format" \
                    -o "$out/$example-$format.pdf")
        done
    fi

    if [ "$epub" -eq 1 ] && [[ "$EPUB_EXAMPLES" == *" $example "* ]]; then
        document="$(example_document "$example")"
        echo "Building $out/$example.epub"
        (cd "$ROOT/examples/$example" && \
            uv run --project "$ROOT" opm transform "$document" -t epub \
                -o "$out/$example.epub")
    fi
done

echo "Wrote $OUT_ROOT"
