# Adaptix Faker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an installable generator for test models, loader input and individual values.

**Architecture:** Adaptix providers resolve generators once per type and recipe. Each run supplies its own context and creates input for Adaptix's loader. Named generators share the same data sources.

**Tech Stack:** Python 3.10+, Adaptix 3.0.0b12, pytest, uv_build.

**Spec:** [Approved design](../specs/2026-12-14-adaptix-faker-design.md)

## Global Constraints

- Work only in `faker/`. Package `adaptix-faker`, import `adaptix_faker`, runtime dependency `adaptix==3.0.0b12`.
- Use only the context RNG. Reuse compiled functions and retain no per-call contexts.
- Defaults are `en_US`, size 1–5, probability of None 0.2, depth 5, recursion probability 0.3, fill all fields.
- Keep Pydantic, SQLAlchemy, msgspec and attrs optional. No database or external Faker.
- Paths below start at `faker/`. Run tests from the repository root with `.tox/py310-extra_new/bin/python -m pytest faker/tests -q`. Run each named test file alone for the red and green checks.

## Review Focus

1. Per-call seeds and configured generators must not perturb other streams.
2. A string name rule must not replace a bool or a nested model.
3. Default factories and excluded parents must survive overrides and mapping.
4. Weighted branches with identical input must obey Adaptix loader order.
5. A repeated model on a sibling path must not look recursive.

---

### Task 1. Context and named generators

**Files:** `pyproject.toml`, `src/adaptix_faker/{__init__,_retort,_context,_locales,_generators}.py`, `tests/test_generators.py`.

**Interfaces:** `GenerationContext.get_or_create(key, factory) -> T`, `Generator[T].configure(**kwargs) -> Generator[T]`, `batch(n: int) -> list[T]`, `unique() -> T`. Use a catalog of context functions shared with field providers.

- [x] Write tests including these cases and run the file to confirm the missing package.

```python
def test_configure_and_unique():
    one = faker.integer.configure(min=1, max=1)
    assert one.batch(2) == [1, 1]
    assert one.unique() == 1
    with pytest.raises(GenerationError):
        one.unique()
    assert faker.integer(min=2, max=2) == 2
```

- [x] Implement locale selection, per-object memoization, localized person and place records, all named functions in the design, bounded retries and isolated settings. Expose them on `FakerRetort(*, seed=None, locale="en_US", recipe=())`.
- [x] Verify both locales, empty batches, invalid weights and identical sequences from two equal seeds. Run the file and expect all cases to pass.
- [x] Commit this unit by path with `git add -- faker && git commit -m "Add localized test value generators" -- faker`.

### Task 2. Retort, recipes and model input

**Files:** `src/adaptix_faker/{_adaptix,_retort,_providers,_model,__init__}.py`, `tests/test_models.py`.

**Interfaces:** Consume context functions from Task 1. Add `FakerRetort.fake_data(tp, *, seed=None, overrides=None) -> Any`, `fake(tp, *, seed=None, overrides=None) -> T`, `get_faker(tp) -> Callable[[], T]`, `fake_provider(pred)`, `fake(pred, generator)` and the class API from the design.

- [x] Write the nested model and recipe tests. Run them before adding the provider API and expect the import to fail.

```python
def test_mapped_override():
    data = faker.fake_data(User, overrides={P[User].city.index: 7}, seed=1)
    assert data["address"]["index"] == 7
    assert faker.fake(User, seed=1).city.index != 7


def test_isolated_seed():
    a, b = FakerRetort(seed=42), FakerRetort(seed=42)
    assert a.fake(User, seed=1) == a.fake(User, seed=1)
    assert a.fake(User) == b.fake(User)
```

- [x] Resolve `FakerRequest` with Adaptix. Implement scalar generation, exact and regex predicates, input shape and crown traversal, default strategy, recipe precedence and scoped overrides. Cache the resulting callables.
- [x] Test bool `name`, nested `city`, loaders, aliases, lists, skipped fields, default factories, context coherence, class providers and 1,000 repeated calls. Run both files and expect green.
- [x] Commit with `git add -- faker && git commit -m "Generate mapped model input through Adaptix recipes" -- faker`.

### Task 3. Compound types and recursion

**Files:** `src/adaptix_faker/{_types,_settings,_providers,_retort,_model,__init__}.py`, `tests/test_types.py`.

**Interfaces:** Add request handlers for collection elements and variants. Add recipe helpers `collection_size(pred, *, min, max)`, `weighted_choice(pred, weights)`, `none_probability(pred, p)`, `fill_defaults(pred, enabled)`, `recursion(pred, *, max_depth, probability)`.

- [x] Write type and recursion tests. Run them and verify missing compound behavior.

```python
def test_bound():
    r = FakerRetort(max_depth=1, recursion_probability=1, collection_size=(1, 1))
    assert r.fake(Node).children[0].children == []
    pair = r.fake(Pair)
    assert pair.left is not pair.right


def test_ambiguous():
    r = FakerRetort(recipe=[weighted_choice(A | B, {B: 1})])
    assert isinstance(r.fake(A | B), A)
```

- [x] Implement the type table in the design, validated sizes and weights, optional values and recursive paths. Preserve field paths when applying descendant rules. Bound retries and raise `GenerationError` on impossible shapes.
- [x] Verify recursion at both probability extremes, impossible cycles, duplicate keys, siblings, generic types, overlapping union input, seeded list items and local settings. Run the full suite and expect green.
- [x] Commit with `git add -- faker && git commit -m "Generate containers, variants and bounded recursive models" -- faker`.

### Task 4. Model integrations and installed examples

**Files:** `tests/test_integrations.py`, `README.md`, `pyproject.toml`, coverage fixes under `src/adaptix_faker/`.

**Interfaces:** Exercise public imports, including the example from the spec, without private consumer imports.

- [x] Add smoke tests for the eight model families, test the README example and run before writing README.

```python
def test_integration(model):
    r = FakerRetort(seed=42)
    assert isinstance(r.fake_data(model), dict)
    assert isinstance(r.fake(model).id, int)
```

- [x] Use key access for TypedDict. Add optional test dependencies, document the API, raw formats, defaults, limits and provider extension.
- [x] Run the complete suite and `ruff check faker`. Build with `uv build faker --out-dir /tmp/adaptix-faker-dist` and verify the README example outside the source tree against the installed wheel.
- [x] Commit with `git add -- faker && git commit -m "Verify model integrations and document Adaptix Faker" -- faker`.
