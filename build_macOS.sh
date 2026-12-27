#!/bin/bash
# ---------------------------------------------------------------------
# This file executes the build command for the macOS Application bundle
# ---------------------------------------------------------------------
set -uo pipefail

PYTHON_VERSION="${PYTHON_VERSION:-3.14.3}"
SRC_DIR="src"
VENV_DIR="build_env.$$"
DMG_STAGING="dmg_staging.$$"

VERBOSE=false
MAKE_DISK=false
KEEP_VENV=false
SETUP_ENVIRONMENT=false

while getopts "hvdes" OPTION; do
    case "$OPTION" in
        h)
            printf "Options:\n"
            printf "  -h  Print help (this)\n"
            printf "  -v  Verbose output\n"
            printf "  -e  Keep Python virtual environment (don't delete)\n"
            printf "  -s  Setup dev environment (Homebrew, Brewfile, pyenv)\n"
            printf "  -d  Make disk image (.dmg)\n"
            exit 0
            ;;
        v)
            VERBOSE=true
            ;;
        d)
            MAKE_DISK=true
            ;;
        e)
            KEEP_VENV=true
            ;;
        s)
            SETUP_ENVIRONMENT=true
            ;;
        *)
            echo "Incorrect option provided. Run with -h for usage." >&2
            exit 1
            ;;
    esac
done

# Prints the provided error message and then exits with an error code
function fail {
    local CODE="${1:-1}"
    local MESSAGE="${2:-Unknown error}"
    echo ""
    printf '\033[31;1;4m*** ERROR: %s ***\033[0m\n' "${MESSAGE}" >&2
    echo ""
    exit "${CODE}"
}

# Exits with error code/message if the previous command failed
function check_failure {
    local CODE="$?"
    local MESSAGE="${1:-Command failed}"
    [[ ${CODE} -eq 0 ]] || fail "${CODE}" "${MESSAGE}"
}

function cleanup {
    rm -rf "${DMG_STAGING}"
    if [ "${KEEP_VENV}" = false ] && [ -d "${VENV_DIR}" ]; then
        rm -rf "${VENV_DIR}"
    fi
}
trap cleanup EXIT

echo "Validate environment..."
OS=$(uname)
if [ "${OS}" != "Darwin" ]; then
    fail 1 "Um... this build script is for macOS."
fi

if [ "${SETUP_ENVIRONMENT}" = true ]; then
    # Install Homebrew (only if you don't have it)
    if ! command -v brew >/dev/null 2>&1; then
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
        check_failure "Failed to install Homebrew"
    fi

    # Install dependencies from Brewfile
    brew bundle install
    check_failure "Failed to install Homebrew dependencies"

    # Install Python with pyenv (skip if already installed)
    pyenv install -s "${PYTHON_VERSION}"
    check_failure "Failed to install Python ${PYTHON_VERSION}"

    # Select Python to use
    pyenv local "${PYTHON_VERSION}" && pyenv rehash
    check_failure "Failed to setup Python ${PYTHON_VERSION}"
fi

# Initialize pyenv if installed so pyenv-managed Python takes precedence
if command -v pyenv >/dev/null 2>&1; then
    eval "$(pyenv init -)"
fi

PYTHON=$(command -v python3 || command -v python || true)
[ -n "${PYTHON}" ] || fail 1 "Python 3 not found. Please rerun with -s to setup the build environment."

PY_VER=$("${PYTHON}" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')
PY_OK=$("${PYTHON}" -c 'import sys; print(1 if sys.version_info >= (3, 10) else 0)')
[[ "${PY_OK}" == "1" ]] || fail 1 "Packaging requires Python 3.10+ (found ${PY_VER}). Please rerun with -s to setup the build environment."
echo "Using Python ${PY_VER} (${PYTHON})"

# Clean up any previous build work
echo "Remove old builds..."
rm -rf ./build ./dist "${SRC_DIR}/__pycache__" ./__pycache__

# Set up and activate virtual environment for dependencies
echo "Setup Python Virtual Environment..."
"${PYTHON}" -m venv "${VENV_DIR}"
check_failure "Failed to initialize python venv"

# shellcheck disable=SC1091
source "./${VENV_DIR}/bin/activate"
check_failure "Failed to activate python venv"

# Install requirements
echo "Install Dependencies..."
python -m pip install --upgrade pip
check_failure "Failed to upgrade pip"
python -m pip install -r "${SRC_DIR}/requirements.txt"
check_failure "Failed to install python requirements"

echo "Build macOS Application Bundle..."
SPEC_FILE="${SRC_DIR}/k40_whisperer.spec"
[ -f "${SPEC_FILE}" ] || fail 1 "Missing PyInstaller spec file: ${SPEC_FILE}"

# Get version from main source file
VERSION=$(grep "^version " "${SRC_DIR}/k40_whisperer.py" | grep -Eo "[0-9]+(\.[0-9]+)+")
[ -n "${VERSION}" ] || fail 1 "Could not determine version from ${SRC_DIR}/k40_whisperer.py"

PYI_LOG_LEVEL="WARN"
if [ "${VERBOSE}" = true ]; then
    PYI_LOG_LEVEL="INFO"
fi

python -OO -m PyInstaller -y --clean --log-level="${PYI_LOG_LEVEL}" "${SPEC_FILE}"
check_failure "Failed to package k40_whisperer bundle"

# Remove standalone CLI binary (keep the .app bundle)
rm -rf dist/k40_whisperer

echo "Copy support files to dist..."
cp "${SRC_DIR}/k40_whisperer_test.svg" "${SRC_DIR}/Change_Log.txt" "${SRC_DIR}/gpl-3.0.txt" README.md dist/
check_failure "Failed to copy support files to dist"

# Clean up the build directory when we are done
echo "Clean up build artifacts..."
rm -rf build

# Deactivate virtual environment (trap handles deletion unless -e was passed)
deactivate

# Build a new disk image
if [ "${MAKE_DISK}" = true ]; then
    echo "Build macOS Disk Image..."
    VOLNAME="K40 Whisperer ${VERSION}"
    VOLFILE="K40-Whisperer-${VERSION}.dmg"

    mkdir -p "${DMG_STAGING}"
    cp -R "dist/K40 Whisperer.app" "${DMG_STAGING}/"
    cp dist/k40_whisperer_test.svg dist/Change_Log.txt dist/gpl-3.0.txt dist/README.md "${DMG_STAGING}/"
    ln -s /Applications "${DMG_STAGING}/Applications"

    rm -f "dist/${VOLFILE}"
    hdiutil create -ov -volname "${VOLNAME}" -srcfolder "${DMG_STAGING}" -format UDZO "dist/${VOLFILE}"
    check_failure "Failed to build k40_whisperer dmg"
fi

echo "Done."
