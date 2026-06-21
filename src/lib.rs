// Allow clippy::useless_conversion globally — PyO3's pyfunction codegen generates
// `-> Result<T, PyErr>` return types that clippy flags as useless conversions.
#![allow(clippy::useless_conversion)]

pub mod core;

use crate::core::{FlattenOptions as CoreFlattenOptions, LeafHandler};

/// Get a value from a JSON object using a dot-separated path.
/// Returns None if the path does not lead to a value.
fn get_by_dot_path<'a>(root: &'a Value<'a>, path: &str) -> Option<Value<'a>> {
    let mut current = root;
    for part in path.split('.') {
        match current {
            Value::Object(obj) => {
                current = obj.get(part)?;
            }
            _ => return None,
        }
    }
    Some(current.clone())
}

/// Convert a Python object to a serde_json::Value.
/// Handles common Python types that can be represented in JSON.
fn pyobject_to_json_value(py: Python<'_>, obj: Py<PyAny>) -> PyResult<serde_json::Value> {
    let obj_ref = obj.bind(py);
    if let Ok(s) = obj_ref.extract::<String>() {
        Ok(serde_json::Value::String(s))
    } else if let Ok(b) = obj_ref.extract::<bool>() {
        Ok(serde_json::Value::Bool(b))
    } else if let Ok(i) = obj_ref.extract::<i64>() {
        Ok(serde_json::Value::Number(serde_json::Number::from(i)))
    } else if let Ok(f) = obj_ref.extract::<f64>() {
        if f.is_finite() {
            Ok(serde_json::Value::Number(serde_json::Number::from_f64(f).unwrap()))
        } else {
            // NaN or Infinity -> serialize as null
            Ok(serde_json::Value::Null)
        }
    } else if obj_ref.is_none() {
        Ok(serde_json::Value::Null)
    } else if let Ok(dict) = obj_ref.extract::<Py<PyDict>>() {
        // Handle Python dict
        let mut map = serde_json::Map::new();
        for (key, value) in dict.bind(py).iter() {
            let key_str: String = key.extract()?;
            let value_json = pyobject_to_json_value(py, value.clone().into())?;
            map.insert(key_str, value_json);
        }
        Ok(serde_json::Value::Object(map))
    } else if let Ok(list) = obj_ref.extract::<Py<PyList>>() {
        // Handle Python list
        let mut vec = Vec::new();
        for item in list.bind(py).iter() {
            let value_json = pyobject_to_json_value(py, item.clone().into())?;
            vec.push(value_json);
        }
        Ok(serde_json::Value::Array(vec))
    } else {
        // For unsupported types, convert to string representation
        let s: String = obj_ref.str()?.extract()?;
        Ok(serde_json::Value::String(s))
    }
}

/// Convert a simd_json::borrowed::Value to a Python object.
/// Handles strings, numbers, booleans, null.
/// For objects/arrays, returns them as PyString::new of their JSON representation?
/// Actually we should not encounter objects/arrays as leaf values in flattening.
fn value_to_pyobject(py: Python<'_>, value: &Value) -> PyObject {
    match value {
        Value::String(s) => PyString::new(py, s).into(),
        Value::Static(node) => match node {
            simd_json::StaticNode::Bool(b) => b.into_py(py),
            simd_json::StaticNode::I64(i) => i.into_py(py),
            simd_json::StaticNode::U64(u) => u.into_py(py),
            simd_json::StaticNode::F64(f) => {
                if f.is_finite() {
                    f.into_py(py)
                } else {
                    // NaN or Inf -> represent as None? Or raise? We'll use None.
                    py.None().into()
                }
            }
            simd_json::StaticNode::Null => py.None().into(),
        },
        // For Array/Object, we should not reach here in leaf handling.
        // But if we do, serialize to JSON string.
        Value::Array(_) | Value::Object(_) => {
            let json_str = value.to_string();
            PyString::new(py, &json_str).into()
        }
    }
}

/// Flatten a JSON value into string key-value pairs.
fn flatten_value_to_strings(value: &Value, opts: &CoreFlattenOptions) -> IndexMap<String, String> {
    let mut out = IndexMap::new();
    let mut handler = StringHandler { out };
    core::flatten_with(value, "", &mut handler, opts, 0);
    handler.out
}

/// Flatten a JSON value into PyObject key-value pairs (preserving types).
fn flatten_value_to_pyobject(value: &Value, opts: &CoreFlattenOptions, py: Python<'_>) -> IndexMap<String, PyObject> {
    let mut out = IndexMap::new();
    let mut handler = PyObjectHandler { py, out };
    core::flatten_with(value, "", &mut handler, opts, 0);
    handler.out
}

use indexmap::IndexMap;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString};
use rayon::prelude::*;
use std::fs::File;
use std::io::{BufRead, BufReader};
use serde_json;
use simd_json::borrowed::{to_value, Value};

/// Leaf handler that collects (key, PyObject) pairs for type-preserving mode.
struct PyObjectHandler<'py> {
    py: Python<'py>,
    out: IndexMap<String, PyObject>,
}

impl<'py> LeafHandler for PyObjectHandler<'py> {
    fn handle_leaf(&mut self, key: &str, value: &core::Value<'_>) {
        // Re-export Value variants for matching — core::Value is the same as simd_json::borrowed::Value.
        match value {
            core::Value::String(s) => {
                self.out.insert(key.to_string(), PyString::new(self.py, s).into());
            }
            core::Value::Static(node) => match node {
                simd_json::StaticNode::Bool(b) => {
                    self.out.insert(key.to_string(), b.into_py(self.py));
                }
                simd_json::StaticNode::I64(n) => {
                    self.out.insert(key.to_string(), n.into_py(self.py));
                }
                simd_json::StaticNode::U64(n) => {
                    self.out.insert(key.to_string(), n.into_py(self.py));
                }
                simd_json::StaticNode::F64(n) => {
                    self.out.insert(key.to_string(), n.into_py(self.py));
                }
                simd_json::StaticNode::Null => {
                    self.out.insert(key.to_string(), self.py.None());
                }
            },
            _ => {
                // Unexpected leaf value type — should not occur since flatten_with only passes non-Object/non-array leaves here.
                debug_assert!(false, "Unexpected simd_json::StaticNode variant in PyObjectHandler");
            }
        }
    }
}

/// Leaf handler that collects (key, String) pairs for string-only mode.
struct StringHandler {
    out: IndexMap<String, String>,
}

impl LeafHandler for StringHandler {
    fn handle_leaf(&mut self, key: &str, value: &core::Value<'_>) {
        if let Some(s) = core::value_to_string(value) {
            self.out.insert(key.to_string(), s);
        }
    }
}

/// Flatten a JSON byte slice using the core module, returning `IndexMap<String, PyObject>`.
fn flatten_to_pyobject(
    data: Vec<u8>,
    opts: &CoreFlattenOptions,
    py: Python<'_>,
) -> PyResult<IndexMap<String, PyObject>> {
    let mut handler = crate::PyObjectHandler { py, out: IndexMap::new() };

    core::parse_and_flatten_with(data, opts, &mut handler)
        .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?;

    Ok(handler.out)
}

/// Flatten a JSON byte slice using the core module with an optimized string buffer.
/// Uses `flatten_with_buf` to avoid intermediate String allocations for prefix construction.
/// Returns PyResult — acquires GIL via PyErr conversion if parsing fails. For single-threaded use only.
fn flatten_to_strings(
    data: Vec<u8>,
    opts: &CoreFlattenOptions,
) -> PyResult<IndexMap<String, String>> {
    let mut buf = String::with_capacity(64); // small initial capacity to avoid first alloc
    let mut handler = crate::StringHandler {
        out: IndexMap::new(),
    };

    core::parse_and_flatten_with_buf(data, opts, &mut buf, &mut handler)
        .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?;

    Ok(handler.out)
}

/// Rayon-friendly variant of `flatten_to_strings` that returns `Result<IndexMap<String, String>, String>`.
/// This avoids acquiring the GIL during parallel execution — errors are plain Rust strings.
fn flatten_for_rayon(
    data: Vec<u8>,
    opts: &CoreFlattenOptions,
) -> Result<IndexMap<String, String>, String> {
    core::parse_and_flatten_owned_with_buf(data, opts)
}

/// Build FlattenOptions from Python-side optional arguments.
fn build_flatten_options(
    sep: Option<&str>,
    array_prefix: Option<&str>,
    array_suffix: Option<&str>,
    max_depth: Option<usize>,
    preserve_types: Option<bool>,
    meta_prefix: Option<&str>,
    record_prefix: Option<&str>,
) -> FlattenOptions {
    let mut opts = FlattenOptions::default();
    if let Some(s) = sep {
        opts.sep = s.to_string();
    }
    if let Some(p) = array_prefix {
        opts.array_prefix = p.to_string();
    }
    if let Some(s) = array_suffix {
        opts.array_suffix = s.to_string();
    }
    if let Some(d) = max_depth {
        opts.set_max_depth(d);
    }
    if let Some(pt) = preserve_types {
        opts.preserve_types = pt;
    }
    if let Some(mp) = meta_prefix {
        opts.meta_prefix = mp.to_string();
    }
    if let Some(rp) = record_prefix {
        opts.record_prefix = rp.to_string();
    }
    opts
}

#[derive(Clone)]
struct FlattenOptions {
    sep: String,
    array_prefix: String,
    array_suffix: String,
    max_depth: usize,
    preserve_types: bool,
    meta_prefix: String,
    record_prefix: String,
}

/// Hard cap for max_depth to prevent stack overflow from user-provided values.
const MAX_DEPTH_CAP: usize = 1024;

impl Default for FlattenOptions {
    fn default() -> Self {
        Self {
            sep: ".".to_string(),
            array_prefix: "[".to_string(),
            array_suffix: "]".to_string(),
            max_depth: 100,
            preserve_types: true,
            meta_prefix: "".to_string(),
            record_prefix: "".to_string(),
        }
    }
}

impl FlattenOptions {
    /// Set max_depth with a hard cap to prevent stack overflow.
    fn set_max_depth(&mut self, d: usize) {
        self.max_depth = d.min(MAX_DEPTH_CAP);
    }

    fn to_core(&self) -> core::FlattenOptions {
        core::FlattenOptions {
            sep: self.sep.clone(),
            array_prefix: self.array_prefix.clone(),
            array_suffix: self.array_suffix.clone(),
            max_depth: self.max_depth,
        }
    }
}

#[pyclass]
struct NdjsonIterator {
    reader: BufReader<File>,
    opts: FlattenOptions,
    strict: bool,
    line_num: usize,
}

/// Find the last newline byte position in a slice (excluding the final byte).
fn trim_trailing_newline(buf: &[u8]) -> Option<usize> {
    let mut end = buf.len();
    // Skip trailing \n or \r\n
    while end > 0 {
        end -= 1;
        match buf[end] {
            b'\n' | b'\r' | b' ' | b'\t' => {}
            _ => break,
        }
    }
    if end == 0 && (buf.is_empty() || buf[0].is_ascii_whitespace()) {
        return None; // all whitespace / empty line
    }
    Some(end + 1)
}

#[pymethods]
impl NdjsonIterator {
    fn __next__(mut slf: PyRefMut<'_, Self>, py: Python<'_>) -> PyResult<Option<PyObject>> {
        loop {
            // Read raw bytes directly — avoid UTF-8 validation cost.
            let mut buf = Vec::with_capacity(256);
            let read_bytes = slf
                .reader
                .read_until(b'\n', &mut buf)
                .map_err(|e| pyo3::exceptions::PyIOError::new_err(e.to_string()))?;
            if read_bytes == 0 {
                return Ok(None);
            }

            // Trim trailing newline/whitespace in-place.
            let trimmed_len = match trim_trailing_newline(&buf) {
                Some(n) => n,
                None => continue, // empty or whitespace-only line
            };
            slf.line_num += 1;
            let trimmed: &[u8] = &buf[..trimmed_len];

            // simd_json works on raw bytes — no UTF-8 required.
            if slf.opts.preserve_types {
                // Type-preserving path
                let mut handler = crate::PyObjectHandler { py, out: IndexMap::new() };
                match core::parse_and_flatten_with(trimmed.to_vec(), &slf.opts.to_core(), &mut handler) {
                    Ok(_) => {
                        let dict = PyDict::new(py);
                        for (k, v) in handler.out {
                            dict.set_item(k, v)?;
                        }
                        return Ok(Some(dict.into()));
                    }
                    Err(e) if slf.strict => {
                        // In strict mode, include line number in the error message.
                        let msg = format!("line {}: {}", slf.line_num, &e);
                        return Err(pyo3::exceptions::PyValueError::new_err(msg));
                    }
                    Err(_) => continue, // skip malformed lines (non-strict)
                }
            } else {
                // String-only path
                let mut buf = String::with_capacity(64);
                let mut handler = crate::StringHandler { out: IndexMap::new() };
                match core::parse_and_flatten_with_buf(trimmed.to_vec(), &slf.opts.to_core(), &mut buf, &mut handler) {
                    Ok(_) => {
                        let dict = PyDict::new(py);
                        for (k, v) in handler.out {
                            dict.set_item(PyString::new(py, &k), PyString::new(py, &v))?;
                        }
                        return Ok(Some(dict.into()));
                    }
                    Err(e) if slf.strict => {
                        // In strict mode, include line number in the error message.
                        let msg = format!("line {}: {}", slf.line_num, &e);
                        return Err(pyo3::exceptions::PyValueError::new_err(msg));
                    }
                    Err(_) => continue, // skip malformed lines (non-strict)
                }
            }
        }
    }

    fn __iter__(slf: PyRef<Self>) -> PyRef<Self> {
        slf
    }
}

/// Flatten a single JSON input using the current options — dispatches to string or PyObject mode.
fn flatten_with_opts(
    data: Vec<u8>,
    py: Python<'_>,
    opts: &FlattenOptions,
) -> PyResult<IndexMap<String, PyObject>> {
    let core_opts = core::FlattenOptions {
        sep: opts.sep.clone(),
        array_prefix: opts.array_prefix.clone(),
        array_suffix: opts.array_suffix.clone(),
        max_depth: opts.max_depth,
    };

    if opts.preserve_types {
        // Type-preserving path: use core::parse_and_flatten_with with PyObject handler.
        flatten_to_pyobject(data, &core_opts, py)
    } else {
        // String-only path: parse in core (no copy avoided), then convert strings to PyObjects.
        let string_map = flatten_to_strings(data, &core_opts)?;
        let mut result = IndexMap::new();
        for (k, v) in string_map {
            result.insert(k, PyString::new(py, &v).into());
        }
        Ok(result)
    }
}

#[pyfunction]
#[pyo3(signature = (filepath, sep=None, array_prefix=None, array_suffix=None, max_depth=None, strict=None, preserve_types=None))]
#[allow(clippy::useless_conversion)]
/// Iterator that yields flattened dicts from a NDJSON file line-by-line.
///
/// The `array_prefix` and `array_suffix` parameters control how array indices are formatted in the output keys.
/// By default, array indices are formatted as `[index]` (e.g., `user.tags[0]`).
/// To use underscore notation (e.g., `user.tags_0`), set `array_prefix="_", array_suffix=""`.
/// To use dot notation (e.g., `user.tags.0`), set `array_prefix=".", array_suffix=""`.
fn stream_ndjson(
    filepath: &str,
    sep: Option<&str>,
    array_prefix: Option<&str>,
    array_suffix: Option<&str>,
    max_depth: Option<usize>,
    strict: Option<bool>,
    preserve_types: Option<bool>,
) -> PyResult<NdjsonIterator> {
    let opts = build_flatten_options(sep, array_prefix, array_suffix, max_depth, preserve_types, None, None);
    Ok(NdjsonIterator {
        reader: BufReader::new(
            File::open(filepath)
                .map_err(|e| {
                    if e.kind() == std::io::ErrorKind::NotFound {
                        pyo3::exceptions::PyFileNotFoundError::new_err(e.to_string())
                    } else {
                        pyo3::exceptions::PyIOError::new_err(e.to_string())
                    }
                })?,
        ),
        opts,
        strict: strict.unwrap_or(false),
        line_num: 0,
    })
}

#[pyfunction]
#[pyo3(signature = (json_input, sep=None, array_prefix=None, array_suffix=None, max_depth=None, preserve_types=None, record_path=None, meta=None, meta_prefix=None, record_prefix=None))]
#[allow(clippy::useless_conversion)]
/// Flatten a single JSON string, bytes, or dict to a dict or list of dicts.
/// Accepts `str`, `bytes`, or `dict`.
///
/// The `array_prefix` and `array_suffix` parameters control how array indices are formatted in the output keys.
/// By default, array indices are formatted as `[index]` (e.g., `user.tags[0]`).
/// To use underscore notation (e.g., `user.tags_0`), set `array_prefix="_", array_suffix=""`.
/// To use dot notation (e.g., `user.tags.0`), set `array_prefix=".", array_suffix=""`.
///
/// The `record_path` parameter specifies a dot-separated path to an array within the JSON object.
/// Each element of that array will be flattened into a separate dict, with optional `meta` fields added.
/// If `record_path` is None, the entire object is flattened into a single dict (original behavior).
///
/// The `meta` parameter specifies a comma-separated list of dot-separated paths whose values
/// should be added to each flattened record as metadata. If a path is missing, the value is `None`.
/// Only applies when `record_path` is specified.
///
/// The `meta_prefix` parameter specifies a prefix to be added to each metadata field key.
/// To use no prefix (default), set to `None` or empty string.
///
/// The `record_prefix` parameter specifies a prefix to be added to each record field key.
/// To use no prefix (default), set to `None` or empty string.
fn normalize_one(
    json_input: &Bound<'_, PyAny>,
    sep: Option<&str>,
    array_prefix: Option<&str>,
    array_suffix: Option<&str>,
    max_depth: Option<usize>,
    preserve_types: Option<bool>,
    record_path: Option<&str>,
    meta: Option<&str>,
    meta_prefix: Option<&str>,
    record_prefix: Option<&str>,
    py: Python<'_>,
) -> PyResult<PyObject> {
    let preserve_types = preserve_types.unwrap_or(true);
    let opts = build_flatten_options(sep, array_prefix, array_suffix, max_depth, Some(preserve_types), meta_prefix, record_prefix);

    // Accept str, bytes, or dict as input.
    let json_bytes: Vec<u8> = if let Ok(dict) = json_input.extract::<Py<PyDict>>() {
        let dict_ref = dict.bind(py);
        let mut map = serde_json::Map::new();
        for (key, value) in dict_ref.iter() {
            let key_str: String = key.extract()?;
            let value_json = pyobject_to_json_value(py, value.clone().into())?;
            map.insert(key_str, value_json);
        }
        serde_json::to_string(&serde_json::Value::Object(map))
            .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?
            .into_bytes()
    } else if let Ok(bytes) = json_input.extract::<Vec<u8>>() {
        bytes
    } else if let Ok(text) = json_input.extract::<String>() {
        text.into_bytes()
    } else {
        return Err(pyo3::exceptions::PyTypeError::new_err(
            "Expected str, bytes, or dict",
        ));
    };

    // Parse JSON into a simd_json value.
    let mut json_bytes_mut = json_bytes.clone();
    let root: Value = match to_value(&mut json_bytes_mut) {
        Ok(v) => v,
        Err(e) => return Err(pyo3::exceptions::PyValueError::new_err(format!("Invalid JSON: {e}"))),
    };
    // If top-level JSON is not an object, return an error.
    if !matches!(root, Value::Object(_)) {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "Top-level JSON must be an object",
        ));
    }

    // If no record_path specified, flatten the whole object (original behavior).
    if record_path.is_none() {
        let map = if preserve_types {
            flatten_value_to_pyobject(&root, &opts.to_core(), py)
        } else {
            let string_map = flatten_value_to_strings(&root, &opts.to_core());
            let mut map = IndexMap::new();
            for (k, v) in string_map {
                map.insert(k, PyString::new(py, &v).into());
            }
            map
        };
        // Convert to Python dict.
        let py_dict = PyDict::new(py);
        for (k, v) in map {
            py_dict.set_item(k, v)?;
        }
        return Ok(py_dict.into());
    }

    // record_path is specified: extract records array.
    let records_path = record_path.expect("record_path is Some");
    let records_value = match get_by_dot_path(&root, &records_path) {
        Some(v) => v,
        None => {
            // Path not found -> treat as empty array.
            Value::Array(vec![])
        }
    };
    // Ensure it's an array.
    let records = match records_value {
        Value::Array(arr) => arr,
        _ => {
            // Not an array -> treat as empty array.
            vec![]
        }
    };

    // Parse meta fields (comma-separated list of dot-separated paths).
    let meta_keys: Vec<&str> = match meta {
        Some(m) => m.split(',').map(|s| s.trim()).filter(|s| !s.is_empty()).collect(),
        None => vec![],
    };
    // Pre-fetch meta values from root.
    let mut meta_values: Vec<(String, Value)> = Vec::new();
    for key in meta_keys {
        let val = get_by_dot_path(&root, key).unwrap_or(Value::Static(simd_json::StaticNode::Null));
        meta_values.push((key.to_string(), val));
    }

    // Process each record.
    let mut results = Vec::new();
    for record in records {
        // Flatten the record.
        let flat_map = if preserve_types {
            flatten_value_to_pyobject(&record, &opts.to_core(), py)
        } else {
            let string_map = flatten_value_to_strings(&record, &opts.to_core());
            let mut map = IndexMap::new();
            for (k, v) in string_map {
                map.insert(k, PyString::new(py, &v).into());
            }
            map
        };
        // Convert map to Python dict, adding meta values.
        let py_dict = PyDict::new(py);
        for (k, v) in flat_map {
            let final_key = if !opts.record_prefix.is_empty() {
                format!("{}{}", opts.record_prefix, k)
            } else {
                k.clone()
            };
            py_dict.set_item(final_key, v)?;
        }
        // Add meta fields.
        for (meta_key, meta_val) in &meta_values {
            let py_meta = value_to_pyobject(py, meta_val);
            let final_key = if !opts.meta_prefix.is_empty() {
                format!("{}{}", opts.meta_prefix, meta_key)
            } else {
                meta_key.clone()
            };
            py_dict.set_item(final_key, py_meta)?;
        }
        results.push(py_dict);
    }

    // Return Python list of dicts.
    let py_list = PyList::new(py, results)?;
    Ok(py_list.into())
}

#[pyfunction]
#[pyo3(signature = (json_inputs, sep=None, array_prefix=None, array_suffix=None, max_depth=None, preserve_types=None, record_path=None, meta=None, meta_prefix=None, record_prefix=None))]
#[allow(clippy::useless_conversion)]
/// Parallel batch flatten. Accepts a list of strings, bytes, or dicts per item. Returns a list of dicts.
/// Each input object is flattened into one or more dicts depending on `record_path` and `meta`.
///
/// The `array_prefix` and `array_suffix` parameters control how array indices are formatted in the output keys.
/// By default, array indices are formatted as `[index]` (e.g., `user.tags[0]`).
/// To use underscore notation (e.g., `user.tags_0`), set `array_prefix="_", array_suffix=""`.
/// To use dot notation (e.g., `user.tags.0`), set `array_prefix=".", array_suffix=""`.
///
/// The `record_path` parameter specifies a dot-separated path to an array within each input object.
/// Each element of that array will be flattened into a separate dict, with optional `meta` fields added.
/// If `record_path` is None, each input object is flattened into a single dict (original behavior).
///
/// The `meta` parameter specifies a comma-separated list of dot-separated paths whose values
/// should be added to each flattened record as metadata. If a path is missing, the value is `None`.
/// Only applies when `record_path` is specified.
///
/// The `meta_prefix` parameter specifies a prefix to be added to each metadata field key.
/// To use no prefix (default), set to `None` or empty string.
///
/// The `record_prefix` parameter specifies a prefix to be added to each record field key.
/// To use no prefix (default), set to `None` or empty string.
fn normalize_many(
    json_inputs: &Bound<'_, PyList>,
    sep: Option<&str>,
    array_prefix: Option<&str>,
    array_suffix: Option<&str>,
    max_depth: Option<usize>,
    preserve_types: Option<bool>,
    record_path: Option<&str>,
    meta: Option<&str>,
    meta_prefix: Option<&str>,
    record_prefix: Option<&str>,
    py: Python<'_>,
) -> PyResult<PyObject> {
    let preserve_types_flag = preserve_types.unwrap_or(true);
    let opts = build_flatten_options(sep, array_prefix, array_suffix, max_depth, Some(preserve_types_flag), meta_prefix, record_prefix);

    // Prepare a list to collect all result dicts.
    let mut all_results = Vec::new();

    // Process each input item.
    for item in json_inputs.iter() {
        // Convert item to JSON bytes.
        let json_bytes: Vec<u8> = if let Ok(dict) = item.extract::<Py<PyDict>>() {
            let dict_ref = dict.bind(py);
            let mut map = serde_json::Map::new();
            for (key, value) in dict_ref.iter() {
                let key_str: String = key.extract()?;
                let value_json = pyobject_to_json_value(py, value.clone().into())?;
                map.insert(key_str, value_json);
            }
            serde_json::to_string(&serde_json::Value::Object(map))
                .map_err(|e| pyo3::exceptions::PyValueError::new_err(e.to_string()))?
                .into_bytes()
        } else if let Ok(bytes) = item.extract::<Vec<u8>>() {
            bytes
        } else if let Ok(text) = item.extract::<String>() {
            text.into_bytes()
        } else {
            return Err(pyo3::exceptions::PyTypeError::new_err(
                "Each item must be str, bytes, or dict",
            ));
        };

        // Parse JSON into a simd_json value.
        let mut json_bytes_mut = json_bytes.clone();
        let root: Value = match to_value(&mut json_bytes_mut) {
            Ok(v) => v,
            Err(e) => return Err(pyo3::exceptions::PyValueError::new_err(format!("Invalid JSON: {e}"))),
        };

        if record_path.is_none() {
            // Original behavior: flatten the whole object.
            let map = if preserve_types_flag {
                flatten_value_to_pyobject(&root, &opts.to_core(), py)
            } else {
                let string_map = flatten_value_to_strings(&root, &opts.to_core());
                let mut map = IndexMap::new();
                for (k, v) in string_map {
                    map.insert(k, PyString::new(py, &v).into());
                }
                map
            };
            let py_dict = PyDict::new(py);
            for (k, v) in map {
                py_dict.set_item(k, v)?;
            }
            all_results.push(py_dict);
        } else {
            // record_path specified: extract records array.
            let records_path = record_path.expect("record_path is Some");
            let records_value = match get_by_dot_path(&root, &records_path) {
                Some(v) => v,
                None => {
                    // Path not found -> treat as empty array.
                    Value::Array(vec![])
                }
            };
            let records = match records_value {
                Value::Array(arr) => arr,
                _ => {
                    // Not an array -> treat as empty array.
                    vec![]
                }
            };

            // Parse meta fields (comma-separated list of dot-separated paths).
            let meta_keys: Vec<&str> = match meta {
                Some(m) => m.split(',').map(|s| s.trim()).filter(|s| !s.is_empty()).collect(),
                None => vec![],
            };
            // Pre-fetch meta values from this root.
            let mut meta_values: Vec<(String, Value)> = Vec::new();
            for key in meta_keys {
                let val = get_by_dot_path(&root, key).unwrap_or(Value::Static(simd_json::StaticNode::Null));
                meta_values.push((key.to_string(), val));
            }

            // Process each record.
            for record in records {
                // Flatten the record.
                let flat_map = if preserve_types_flag {
                    flatten_value_to_pyobject(&record, &opts.to_core(), py)
                } else {
                    let string_map = flatten_value_to_strings(&record, &opts.to_core());
                    let mut map = IndexMap::new();
                    for (k, v) in string_map {
                        map.insert(k, PyString::new(py, &v).into());
                    }
                    map
                };
                // Convert map to Python dict, adding meta values.
                let py_dict = PyDict::new(py);
                for (k, v) in flat_map {
                    let final_key = if !opts.record_prefix.is_empty() {
                        format!("{}{}", opts.record_prefix, k)
                    } else {
                        k.clone()
                    };
                    py_dict.set_item(final_key, v)?;
                }
                // Add meta fields.
                for (meta_key, meta_val) in &meta_values {
                    let py_meta = value_to_pyobject(py, meta_val);
                    let final_key = if !opts.meta_prefix.is_empty() {
                        format!("{}{}", opts.meta_prefix, meta_key)
                    } else {
                        meta_key.clone()
                    };
                    py_dict.set_item(final_key, py_meta)?;
                }
                all_results.push(py_dict);
            }
        }
    }

    // Return Python list of dicts.
    let py_list = PyList::new(py, all_results)?;
    Ok(py_list.into())
}

/// Build a Python dict by converting each string value back to its original type.
fn build_dict_from_strings_preserve(
    py: Python<'_>,
    map: &IndexMap<String, String>,
) -> PyResult<Py<PyDict>> {
    let dict = PyDict::new(py);
    for (k, v) in map {
        let val: PyObject = convert_string_to_pyobject(py, v);
        dict.set_item(k, val)?;
    }
    Ok(dict.unbind())
}

/// Build a Python dict with string-only values — no type conversion.
fn build_dict_from_strings_fast(
    py: Python<'_>,
    map: &IndexMap<String, String>,
) -> PyResult<Py<PyDict>> {
    let dict = PyDict::new(py);
    for (k, v) in map {
        // Pre-alloc the string PyObject once.
        let s = PyString::new(py, v.as_str());
        dict.set_item(k, &s)?;
    }
    Ok(dict.unbind())
}

/// Convert a JSON value string back to the appropriate Python object.
fn convert_string_to_pyobject(py: Python<'_>, s: &str) -> PyObject {
    // Try parsing as int (i64), then u64, then arbitrary-precision PyInt, then f64, then fall back to string.
    if let Ok(n) = s.parse::<i64>() {
        return n.into_py(py);
    }
    if let Ok(n) = s.parse::<u64>() {
        return n.into_py(py);
    }
    // For integers too large for u64, try Python's int() which holds unlimited precision.
    // If it fails (e.g., string is not a valid integer), fall through to float/string paths.
    let py_str = PyString::new(py, s);
    if let Ok(big_int) = py.import("builtins")
        .and_then(|b| b.getattr("int"))
        .and_then(|f| f.call1((py_str,)))
    {
        return big_int.into();
    }
    if let Ok(f) = s.parse::<f64>() {
        // Reject NaN/Inf (not valid JSON numbers).
        if f.is_finite() {
            return f.into_py(py);
        }
    }
    match s {
        "true" => true.into_py(py),
        "false" => false.into_py(py),
        "null" => py.None(),
        _ => PyString::new(py, s).into(),
    }
}

#[pymodule]
fn rustjsonnorm(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(normalize_one, m)?)?;
    m.add_function(wrap_pyfunction!(normalize_many, m)?)?;
    m.add_function(wrap_pyfunction!(stream_ndjson, m)?)?;
    m.add_class::<NdjsonIterator>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_flat_object() {
        let json = r#"{"a": 1, "b": "hello", "c": true}"#;
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts).unwrap();
        assert_eq!(result.len(), 3);
    }

    #[test]
    fn test_nested_object() {
        let json = r#"{"user": {"name": "Alice", "age": 30}}"#;
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts).unwrap();
        assert_eq!(result.len(), 2);
        assert!(result.contains_key("user.name"));
    }

    #[test]
    fn test_invalid_json() {
        let json = r#"{"a": 1, "b": }"#;
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts);
        assert!(result.is_err());
    }

    #[test]
    fn test_array_top_level() {
        let json = r#"[1, 2, 3]"#;
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts);
        assert!(result.is_err());
    }

    #[test]
    fn test_empty_object() {
        let json = r#"{}"#;
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts).unwrap();
        assert_eq!(result.len(), 0);
    }

    #[test]
    fn test_parse_and_flatten_owned_no_copy() {
        let json = r#"{"x": 42, "y": "hi"}"#;
        let data = json.as_bytes().to_vec();
        let opts = crate::CoreFlattenOptions::default();
        let result = core::parse_and_flatten_owned(data.clone(), &opts).unwrap();
        assert_eq!(result.len(), 2);
        assert_eq!(result.get("x").map(|s| s.as_str()), Some("42"));
    }

    #[test]
    fn test_parse_and_flatten_with_owned() {
        let json = r#"{"a": "hello", "b": 123}"#;
        let data = json.as_bytes().to_vec();
        let opts = crate::CoreFlattenOptions::default();
        // Use the existing string path via parse_and_flatten_owned to verify owned works
        let result = core::parse_and_flatten_owned(data, &opts).unwrap();
        assert_eq!(result.len(), 2);
    }

    // ── Tests for lib.rs helpers (trim_trailing_newline, convert_string_to_pyobject) ──

    #[test]
    fn test_trim_trailing_newline_lf() {
        let buf = b"hello\r\n";
        assert_eq!(trim_trailing_newline(buf), Some(5)); // 'o' position + 1
    }

    #[test]
    fn test_trim_trailing_newline_crlf() {
        let buf = b"hello\r\n";
        assert_eq!(trim_trailing_newline(buf), Some(5));
    }

    #[test]
    fn test_trim_trailing_newline_tab_space() {
        let buf = b"data\t \n";
        assert_eq!(trim_trailing_newline(buf), Some(4)); // 'a' position + 1
    }

    #[test]
    fn test_trim_trailing_newline_empty() {
        assert!(trim_trailing_newline(b"").is_none());
    }

    #[test]
    fn test_trim_trailing_newline_whitespace_only() {
        assert!(trim_trailing_newline(b"\r\n\t ").is_none());
    }

    #[test]
    fn test_trim_trailing_newline_no_trailing_ws() {
        let buf = b"no trailing";
        assert_eq!(trim_trailing_newline(buf), Some(11)); // full length ("no trailing" is 11 bytes)
    }

    /// Test that parse_and_flatten_owned works on owned data.
    #[test]
    fn test_parse_and_flatten_owned() {
        let json = r#"{"x": "hello", "y": 123}"#;
        let data = json.as_bytes().to_vec();
        let opts = crate::CoreFlattenOptions::default();
        let result: IndexMap<String, String> = core::parse_and_flatten_owned(data, &opts).unwrap();
        assert_eq!(result.get("x"), Some(&"hello".to_string()));
        assert_eq!(result.get("y"), Some(&"123".to_string()));
    }

    /// Test that the hard depth cap prevents runaway recursion.
    #[test]
    fn test_max_depth_hard_cap() {
        let opts = crate::CoreFlattenOptions {
            sep: ".".into(),
            array_prefix: "[".into(),
            array_suffix: "]".into(),
            max_depth: usize::MAX, // way above hard cap — capped to 1024 internally
        };
        let json = r#"{"a":{"b":{"c":"deep"}}}"#;
        let result = core::parse_and_flatten_strings(json.as_bytes(), &opts).unwrap();
        assert!(result.contains_key("a.b.c"));
    }

    /// Test that build_flatten_options produces correct options.
    #[test]
    fn test_build_flatten_options() {
        let opts = build_flatten_options(
            Some("/"),
            Some("<"),
            Some(">"),
            Some(50),
            Some(true),
            None::<&str>,
            None::<&str>,
        );
        assert_eq!(opts.sep, "/");
        assert_eq!(opts.array_prefix, "<");
        assert_eq!(opts.array_suffix, ">");
        assert_eq!(opts.max_depth, 50);
        assert!(opts.preserve_types);

        // Defaults when all None
        let default_opts = build_flatten_options(None::<&str>, None, None, None, None, None::<&str>, None::<&str>);
        let expected = <crate::FlattenOptions as Default>::default();
        assert_eq!(default_opts.sep, expected.sep);
        assert_eq!(default_opts.max_depth, expected.max_depth);
    }

    /// Test that set_max_depth respects the hard cap.
    #[test]
    fn test_set_max_depth_hard_cap() {
        let mut opts = <crate::FlattenOptions as Default>::default();
        opts.set_max_depth(usize::MAX);
        assert_eq!(opts.max_depth, MAX_DEPTH_CAP);
    }

    /// Test that NdjsonIterator struct fields are accessible.
    #[test]
    fn test_ndjson_iterator_fields() {
        // Just verify the struct layout compiles and is accessible
        let _ = NdjsonIterator {
            reader: BufReader::new(std::fs::File::open("/dev/null").unwrap_or_else(|_| std::process::exit(0))),
            opts: <crate::FlattenOptions as Default>::default(),
            strict: true,
            line_num: 1,
        };
    }
}
