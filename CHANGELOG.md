# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Property-based fuzz test for `parse_and_flatten_strings` using proptest
- Security audit steps in CI: `cargo audit` and `safety` check for Python dependencies
- Dependency pinning for reproducible builds (simd-json, indexmap, rayon, memchr)
- Added `meta_prefix` and `record_prefix` parameters to `normalize_one`, `normalize_many`, and `stream_ndjson` functions for customizing metadata and record field prefixes.
- Initial changelog

### Changed
- Updated Cargo.toml to pin exact dependency versions
- Updated .github/workflows/ci.yml to include security auditing job
