# Meal Planning

A local-first meal planning workspace. Phase 1 is a simple ingredient tracker:

- reusable ingredient list
- quick `have` / `do not have` status
- optional notes
- seed ingredients from a plain text file
- separate development and production SQLite databases

## Run the App

Development database:

```sh
python3 server/app.py
```

Then open:

```text
http://localhost:8080
```

Production database:

```sh
MEAL_PLANNING_ENV=production python3 server/app.py
```

## Seed Ingredients

Edit `data/seed-ingredients.txt`, one ingredient per line:

```text
jasmine rice
green lentils
chickpeas
```

Blank lines and lines starting with `#` are ignored.

In the app, use the import button to add seed ingredients. Existing ingredient names are skipped.

## Planning Snapshot

Use `Planning snapshot` in the app to generate markdown from the current tracker.

The snapshot includes:

- ingredients currently available
- ingredients not currently available
- ingredient notes

From the dialog you can copy the markdown into a planning conversation or download it as a dated `.md` file.

## Planning Brief

Use `Planning brief` in the app to generate a fuller meal-planning prompt. It combines:

- standing preferences
- weekly planning questions
- current ingredient snapshot

Copy the brief into a planning conversation when you are ready to build a weekly dinner plan.

## Meal Plans

Use `meal-plans/TEMPLATE.md` as the starting format for weekly dinner plans.

## Data Files

```text
data/meal-planning.dev.sqlite
data/meal-planning.sqlite
meal-plans/
```

The development database is used by default so experiments do not affect production data.

## Health and Planning Defaults

Standing planning preferences captured so far:

- Mediterranean diet as the usual planning baseline
- no garlic
- avoid heavy dairy
- avoid highly processed ingredients
- dinners for 2 adults
