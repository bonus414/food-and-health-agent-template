-- Seed data for food-and-health-agent-template
--
-- Load after running the agent once (so the DB and schema exist):
--   sqlite3 data/agent.sqlite < examples/seed-data.sql
--
-- Running it a second time is safe — all rows use INSERT OR IGNORE.

-- Pantry rows
INSERT OR IGNORE INTO pantry (item, item_lc, category, quantity)
VALUES
    ('Rolled Oats',  'rolled oats', 'grains',   '1 lb bag'),
    ('Eggs',         'eggs',        'protein',  '1 dozen'),
    ('Baby Spinach', 'baby spinach','vegetables','5 oz bag');

-- Recipe row
INSERT OR IGNORE INTO recipes
    (name, name_lc, servings, ingredients, instructions,
     calories, protein_g, fiber_g, sodium_mg, tags, notes)
VALUES (
    'Overnight Oats',
    'overnight oats',
    1,
    '½ cup rolled oats, ½ cup milk (any kind), ¼ cup Greek yogurt, 1 tbsp chia seeds, ½ banana sliced, drizzle of honey',
    '1. Combine oats, milk, yogurt, and chia seeds in a jar. Stir well. 2. Seal and refrigerate overnight (at least 6 hours). 3. In the morning, top with banana and honey.',
    380,
    18.0,
    6.0,
    120,
    'breakfast,make-ahead,vegetarian',
    'Swap honey for maple syrup to keep it vegan. Works great with frozen fruit too.'
);
