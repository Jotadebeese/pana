import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  applyGentleNeedsDecay,
  clampRoomPos,
  computeUnlockedMementos,
  createFreshCat,
  DEFAULT_HOUSEHOLD,
  getAllCatSpriteUrls,
  getCatBondLevel,
  getCatSpriteUrl,
  ITEM_META_MAP,
  PRESET_ROOMS,
  SHOP_DECOR_ITEMS,
} from '../src/lib/catStore.ts';
import {
  commandCatToItem,
  commandCatToPoint,
  createSimCat,
  getSimCatPose,
  stepCatSimulation,
} from '../src/lib/catSimulation.ts';
import { getDepthScale, resolveCatFramePose } from '../src/lib/roomRenderer.ts';

test('Every preset cat coat has all 7 distinct animation frames (sit, blink, walk1, walk2, eat, pounce, sleep)', () => {
  for (const coat of ['tabby', 'calico', 'tuxedo', 'blue']) {
    const cat = createFreshCat({
      id: `test-${coat}`,
      name: coat,
      coat,
      sex: 'boy',
      ageStage: 'adult',
      weightKg: 4.5,
      petsCount: 0,
    });
    const urls = getAllCatSpriteUrls(cat);
    assert.equal(urls.length, 7, `${coat} should have 7 unique sprite poses`);
    assert.notEqual(getCatSpriteUrl(cat, 'walk1'), getCatSpriteUrl(cat, 'walk2'));
    assert.notEqual(getCatSpriteUrl(cat, 'sit'), getCatSpriteUrl(cat, 'blink'));
    assert.notEqual(getCatSpriteUrl(cat, 'eat'), getCatSpriteUrl(cat, 'pounce'));
  }
});

test('Custom AI-generated 4-frame cat resolves distinct sit, walk1, walk2, and sleep frames', () => {
  const customCat = createFreshCat({
    id: 'cat-custom-1',
    name: 'Nori',
    coat: 'custom',
    customSpriteDataUrl: 'data:image/webp;base64,SIT',
    customSprites: {
      sit: 'data:image/webp;base64,SIT',
      walk1: 'data:image/webp;base64,WALK1',
      walk2: 'data:image/webp;base64,WALK2',
      sleep: 'data:image/webp;base64,SLEEP',
    },
    sex: 'boy',
    ageStage: 'adult',
    weightKg: 4.2,
    petsCount: 0,
  });
  assert.equal(getCatSpriteUrl(customCat, 'sit'), 'data:image/webp;base64,SIT');
  assert.equal(getCatSpriteUrl(customCat, 'walk1'), 'data:image/webp;base64,WALK1');
  assert.equal(getCatSpriteUrl(customCat, 'walk2'), 'data:image/webp;base64,WALK2');
  assert.equal(getCatSpriteUrl(customCat, 'sleep'), 'data:image/webp;base64,SLEEP');
});

test('Perspective depth scaling grows smoothly from back wall to foreground', () => {
  const back = getDepthScale(45);
  const mid = getDepthScale(66);
  const front = getDepthScale(88);
  assert.ok(back < mid && mid < front);
  assert.ok(back >= 0.75 && front <= 1.12);
});

test('Multi-frame cat renderer alternates walk1 <-> walk2 and triggers periodic blink', () => {
  const walkingCat = { ...createSimCat('cat-1', { x: 50, y: 75 }, 0), behavior: 'walking' };
  const p0 = resolveCatFramePose({ ...walkingCat, animTime: 0.01 }, 0, 0);
  const p1 = resolveCatFramePose({ ...walkingCat, animTime: 0.16 }, 0.16, 0);
  assert.equal(p0, 'walk1');
  assert.equal(p1, 'walk2');

  const pettedCat = createSimCat('cat-1', { x: 50, y: 75 }, 0);
  assert.equal(resolveCatFramePose(pettedCat, 1.0, 2.0), 'blink');
});

test('Room catalog has 4 preset themes and 13 interactive items with valid coordinates', () => {
  assert.equal(PRESET_ROOMS.length, 4);
  assert.equal(SHOP_DECOR_ITEMS.length, 13);
  for (const item of SHOP_DECOR_ITEMS) {
    assert.ok(ITEM_META_MAP[item.id]);
    assert.ok(item.defaultPos.x >= 10 && item.defaultPos.x <= 90, `bad x for ${item.id}`);
    assert.ok(item.defaultPos.y >= 16 && item.defaultPos.y <= 90, `bad y for ${item.id}`);
  }
});

test('Coordinate clamping enforces safe interior bounds', () => {
  assert.deepEqual(clampRoomPos({ x: -20, y: 120 }), { x: 10, y: 90 });
  assert.deepEqual(clampRoomPos({ x: 99, y: 2 }), { x: 90, y: 16 });
});

test('Bond levels & mementos unlock progressively and needs decay stays cozy (never 0)', () => {
  assert.equal(getCatBondLevel(0).level, 1);
  assert.equal(getCatBondLevel(30).level, 2);
  assert.equal(getCatBondLevel(400).level, 6);
  assert.deepEqual(computeUnlockedMementos(85, []), ['bell', 'origami_fish']);

  const cat = DEFAULT_HOUSEHOLD.cats[0];
  const decayed = applyGentleNeedsDecay(
    { ...cat, lastCareTs: Date.now() - 1000 * 60 * 60 * 48 },
    Date.now()
  );
  assert.equal(decayed.hunger, 25);
  assert.equal(decayed.hydration, 25);
  assert.equal(decayed.joy, 35);
});

test('Autonomous cat walks with paw dust to a newly placed Cardboard Box and curls up napping', () => {
  let cats = [createSimCat('cat-1', { x: 75, y: 80 }, 0)];
  const items = [{ id: 'box', x: 25, y: 65 }];

  cats[0] = commandCatToItem(cats[0], items[0], '!');
  assert.equal(cats[0].behavior, 'walking');

  let wiggledBox = false;
  let sawDust = false;
  for (let i = 0; i < 120; i++) {
    const res = stepCatSimulation(cats, { dt: 0.05, items, laserPos: null, rng: () => 0.4 });
    cats = res.cats;
    if (res.events.some((e) => e.kind === 'wiggle_item' && e.itemId === 'box')) wiggledBox = true;
    if (res.events.some((e) => e.kind === 'paw_dust')) sawDust = true;
    if (cats[0].behavior === 'napping') break;
  }

  assert.equal(cats[0].behavior, 'napping');
  assert.equal(getSimCatPose(cats[0]), 'sleep');
  assert.equal(wiggledBox, true);
  assert.equal(sawDust, true);
});

test('Cat leaps onto Cedar Cat Tree perch and chases live Laser Pointer dot', () => {
  let cats = [createSimCat('cat-1', { x: 50, y: 80 }, 0)];
  const items = [{ id: 'cattree', x: 40, y: 50 }];

  cats[0] = commandCatToItem(cats[0], items[0]);
  let sawJumpArc = false;
  for (let i = 0; i < 100; i++) {
    const res = stepCatSimulation(cats, { dt: 0.05, items, laserPos: null, rng: () => 0.5 });
    cats = res.cats;
    if (cats[0].jumpHeight > 4) sawJumpArc = true;
    if (cats[0].behavior === 'perched') break;
  }
  assert.equal(sawJumpArc, true);
  assert.equal(cats[0].behavior, 'perched');

  let catches = 0;
  for (let i = 0; i < 80; i++) {
    const res = stepCatSimulation(cats, {
      dt: 0.05,
      items,
      laserPos: { x: 78, y: 72 },
      rng: () => 0.5,
    });
    cats = res.cats;
    catches += res.events.filter((e) => e.kind === 'laser_catch').length;
  }
  assert.equal(cats[0].behavior, 'chasing_laser');
  assert.ok(catches >= 1, 'Cat should pounce on the laser dot');
});

test('Tapping empty floor calls cat to walk there safely within bounds', () => {
  let cats = [createSimCat('cat-1', { x: 20, y: 80 }, 0)];
  cats[0] = commandCatToPoint(cats[0], { x: 70, y: 65 });
  assert.equal(cats[0].behavior, 'walking');
  for (let i = 0; i < 100; i++) {
    cats = stepCatSimulation(cats, { dt: 0.05, items: [], laserPos: null, rng: () => 0.5 }).cats;
    if (cats[0].behavior === 'idle') break;
  }
  assert.ok(Math.abs(cats[0].x - 70) < 2);
  assert.ok(Math.abs(cats[0].y - 65) < 2);
});
