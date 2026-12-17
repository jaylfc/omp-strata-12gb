### Fixed
- scripts/strata-vision.sh: the file-permissions variable no longer clobbers the vision mode (renamed to file_mode; portable stat fallback kept), so settings.env keeps the requested STRATA_VISION value
