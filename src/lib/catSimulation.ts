import type { RoomPos, ShopDecorId } from '../types/feline';
import type { CatSpritePose } from './catStore';
import { clampRoomPos, ITEM_META_MAP } from './catStore';

export type CatBehavior =
  | 'idle'
  | 'walking'
  | 'eating'
  | 'drinking'
  | 'playing'
  | 'scratching'
  | 'napping'
  | 'perched'
  | 'sniffing'
  | 'litter'
  | 'grooming'
  | 'zoomies'
  | 'chasing_laser'
  | 'social_boop';

export interface SimCat {
  id: string;
  x: number;
  y: number;
  facing: 'left' | 'right';
  behavior: CatBehavior;
  /** Target point when walking / zooming / chasing */
  targetX: number;
  targetY: number;
  /** Item the cat is heading toward or currently interacting with */
  targetItemId: ShopDecorId | null;
  /** Behavior to enter once the cat arrives at targetItemId */
  pendingBehavior: CatBehavior | null;
  /** Remaining duration (seconds) in current stationary behavior */
  timer: number;
  /** Continuous animation clock (seconds) */
  animTime: number;
  /** Temporary jump height offset in % of stage height (for pouncing / jumping on cat tree) */
  jumpHeight: number;
  /** Speed multiplier */
  speed: number;
  /** Cooldown before next ambient particle (Zzz, hearts, drops, notes) */
  particleCooldown: number;
  /** Friend cat id if performing a social nose-boop */
  friendCatId: string | null;
  /** Temporary override thought/emote text */
  emoteText: string | null;
  emoteTimer: number;
}

export interface PlacedItemSnapshot {
  id: ShopDecorId;
  x: number;
  y: number;
}

export interface SimEvent {
  kind: 'particle' | 'wiggle_item' | 'emote' | 'laser_catch' | 'social_boop' | 'paw_dust';
  catId: string;
  x: number;
  y: number;
  text?: string;
  color?: string;
  itemId?: ShopDecorId;
}

export interface StepContext {
  dt: number;
  items: PlacedItemSnapshot[];
  laserPos: RoomPos | null;
  rng?: () => number;
}

function randRange(min: number, max: number, rng: () => number): number {
  return min + rng() * (max - min);
}

function clampFloor(x: number, y: number): RoomPos {
  return {
    x: Math.max(12, Math.min(88, x)),
    y: Math.max(46, Math.min(88, y)),
  };
}

export function createSimCat(id: string, pos: RoomPos, index: number): SimCat {
  return {
    id,
    x: pos.x,
    y: pos.y,
    facing: index % 2 === 0 ? 'right' : 'left',
    behavior: 'idle',
    targetX: pos.x,
    targetY: pos.y,
    targetItemId: null,
    pendingBehavior: null,
    // Start moving quickly (~0.8s) so the room feels immediately alive when opened!
    timer: 0.75 + index * 0.65,
    animTime: index * 0.9,
    jumpHeight: 0,
    speed: 22,
    particleCooldown: 0.5,
    friendCatId: null,
    emoteText: null,
    emoteTimer: 0,
  };
}

export function getSimCatPose(cat: SimCat): CatSpritePose {
  if (cat.behavior === 'napping') return 'sleep';
  if (cat.behavior === 'eating' || cat.behavior === 'drinking') return 'eat';
  if (cat.behavior === 'playing' || cat.behavior === 'scratching') return 'pounce';
  if (
    cat.behavior === 'walking' ||
    cat.behavior === 'zoomies' ||
    cat.behavior === 'chasing_laser'
  ) {
    return Math.floor(cat.animTime * 7.5) % 2 === 0 ? 'walk1' : 'walk2';
  }
  return 'sit';
}

export function getBehaviorFromItem(itemId: ShopDecorId): CatBehavior {
  const meta = ITEM_META_MAP[itemId];
  switch (meta.interaction) {
    case 'eat':
      return 'eating';
    case 'drink':
      return 'drinking';
    case 'play':
      return 'playing';
    case 'scratch':
      return 'scratching';
    case 'nap':
      return 'napping';
    case 'perch':
      return 'perched';
    case 'litter':
      return 'litter';
    case 'sniff':
    default:
      return 'sniffing';
  }
}

export function getBehaviorLabel(cat: SimCat): string {
  switch (cat.behavior) {
    case 'eating':
      return 'Munching wet food';
    case 'drinking':
      return 'Sipping fresh water';
    case 'playing':
      return 'Playing with toy!';
    case 'scratching':
      return 'Stretching & scratching';
    case 'napping':
      return cat.targetItemId === 'box'
        ? 'Box nap~'
        : cat.targetItemId === 'kotatsu'
          ? 'Toasty kotatsu nap'
          : cat.targetItemId === 'bed'
            ? 'Curled in sakura bed'
            : 'Sunbeam nap';
    case 'perched':
      return 'Surveying from cat tree';
    case 'sniffing':
      return 'Exploring room';
    case 'litter':
      return 'Tidy litter visit';
    case 'grooming':
      return 'Grooming paws';
    case 'zoomies':
      return 'ZOOMIES!!';
    case 'chasing_laser':
      return 'Chasing laser dot!';
    case 'social_boop':
      return 'Nose boop! ♥';
    case 'walking':
      return cat.targetItemId
        ? `Heading to ${ITEM_META_MAP[cat.targetItemId]?.shortLabel ?? 'item'}`
        : 'Strolling around';
    case 'idle':
    default:
      return 'Relaxing';
  }
}

/**
 * Commands a specific cat to immediately trot over and interact with a placed item.
 * Used when the player taps Feed/Water, taps a piece of furniture, or places a brand-new item!
 */
export function commandCatToItem(
  cat: SimCat,
  item: PlacedItemSnapshot,
  emote?: string
): SimCat {
  const meta = ITEM_META_MAP[item.id];
  const dest = clampRoomPos({
    x: item.x + meta.catOffset.dx,
    y: item.y + meta.catOffset.dy,
  });

  return {
    ...cat,
    behavior: 'walking',
    targetX: dest.x,
    targetY: dest.y,
    targetItemId: item.id,
    pendingBehavior: getBehaviorFromItem(item.id),
    friendCatId: null,
    speed: 24,
    facing: dest.x >= cat.x ? 'right' : 'left',
    emoteText: emote ?? '!',
    emoteTimer: 1.5,
  };
}

/**
 * Commands a cat to curiously walk to a tapped floor point in the room.
 */
export function commandCatToPoint(cat: SimCat, pos: RoomPos): SimCat {
  const dest = clampFloor(pos.x, pos.y);
  return {
    ...cat,
    behavior: 'walking',
    targetX: dest.x,
    targetY: dest.y,
    targetItemId: null,
    pendingBehavior: 'idle',
    friendCatId: null,
    speed: 22,
    facing: dest.x >= cat.x ? 'right' : 'left',
    emoteText: '?',
    emoteTimer: 1.1,
  };
}

function pickNextAction(
  cat: SimCat,
  allCats: SimCat[],
  items: PlacedItemSnapshot[],
  rng: () => number
): SimCat {
  // Find items not already claimed by another cat
  const claimed = new Set<ShopDecorId>();
  for (const other of allCats) {
    if (other.id !== cat.id && other.targetItemId) {
      claimed.add(other.targetItemId);
    }
  }
  const availableItems = items.filter((it) => !claimed.has(it.id));

  const roll = rng();

  // 58% chance to actively walk over and use an available room item!
  if (availableItems.length > 0 && roll < 0.58) {
    // Slightly prefer fun furniture over litter box
    const weighted = availableItems.flatMap((it) =>
      it.id === 'litter' ? [it] : it.id === 'box' || it.id === 'kotatsu' || it.id === 'bed' || it.id === 'cattree' || it.id === 'teaser' || it.id === 'scratcher' ? [it, it, it] : [it, it]
    );
    const chosen = weighted[Math.floor(rng() * weighted.length)] ?? availableItems[0];
    const meta = ITEM_META_MAP[chosen.id];
    const dest = clampRoomPos({
      x: chosen.x + meta.catOffset.dx,
      y: chosen.y + meta.catOffset.dy,
    });
    return {
      ...cat,
      behavior: 'walking',
      targetX: dest.x,
      targetY: dest.y,
      targetItemId: chosen.id,
      pendingBehavior: getBehaviorFromItem(chosen.id),
      friendCatId: null,
      speed: 21 + rng() * 5,
      facing: dest.x >= cat.x ? 'right' : 'left',
    };
  }

  // 12% chance (if 2+ cats) to walk over and nose-boop a friend cat!
  if (allCats.length > 1 && roll < 0.70) {
    const friends = allCats.filter((o) => o.id !== cat.id && o.behavior !== 'perched');
    if (friends.length > 0) {
      const friend = friends[Math.floor(rng() * friends.length)];
      const dest = clampFloor(friend.x + (friend.x > 50 ? -11 : 11), friend.y);
      return {
        ...cat,
        behavior: 'walking',
        targetX: dest.x,
        targetY: dest.y,
        targetItemId: null,
        pendingBehavior: 'social_boop',
        friendCatId: friend.id,
        speed: 22,
        facing: dest.x >= cat.x ? 'right' : 'left',
      };
    }
  }

  // 10% chance to curl up for a warm sunbeam nap on the floor
  if (roll < 0.80) {
    return {
      ...cat,
      behavior: 'napping',
      targetItemId: null,
      pendingBehavior: null,
      friendCatId: null,
      timer: randRange(5.0, 8.0, rng),
      particleCooldown: 0.9,
      jumpHeight: 0,
    };
  }

  // 8% chance to sit and groom paws
  if (roll < 0.88) {
    return {
      ...cat,
      behavior: 'grooming',
      targetItemId: null,
      pendingBehavior: null,
      friendCatId: null,
      timer: randRange(3.2, 5.0, rng),
      particleCooldown: 1.0,
      jumpHeight: 0,
    };
  }

  // 12% chance: playful floor stroll or lively zoomies burst!
  const isZoom = rng() < 0.42;
  const dest = clampFloor(randRange(16, 84, rng), randRange(54, 86, rng));
  return {
    ...cat,
    behavior: isZoom ? 'zoomies' : 'walking',
    targetX: dest.x,
    targetY: dest.y,
    targetItemId: null,
    pendingBehavior: 'idle',
    friendCatId: null,
    speed: isZoom ? 42 : 21,
    facing: dest.x >= cat.x ? 'right' : 'left',
    emoteText: isZoom ? 'NYOOM!' : null,
    emoteTimer: isZoom ? 1.2 : 0,
  };
}

/**
 * Advances all cats by `dt` seconds and returns updated cats + visual/audio events.
 */
export function stepCatSimulation(
  cats: SimCat[],
  ctx: StepContext
): { cats: SimCat[]; events: SimEvent[] } {
  const dt = Math.min(0.06, Math.max(0.001, ctx.dt));
  const rng = ctx.rng ?? Math.random;
  const events: SimEvent[] = [];
  const itemMap = new Map<ShopDecorId, PlacedItemSnapshot>(ctx.items.map((i) => [i.id, i]));

  const nextCats = cats.map((raw) => {
    const cat: SimCat = {
      ...raw,
      animTime: raw.animTime + dt,
      emoteTimer: Math.max(0, raw.emoteTimer - dt),
      emoteText: raw.emoteTimer - dt > 0 ? raw.emoteText : null,
      particleCooldown: raw.particleCooldown - dt,
    };

    // Drop targetItemId cleanly if the user removed that item
    if (cat.targetItemId && !itemMap.has(cat.targetItemId)) {
      cat.targetItemId = null;
      if (cat.behavior !== 'idle' && cat.behavior !== 'walking') {
        cat.behavior = 'idle';
        cat.timer = 1.5;
        cat.jumpHeight = 0;
      }
    }

    // LIVE LASER / FEATHER CHASE OVERRIDE!
    if (ctx.laserPos) {
      const dx = ctx.laserPos.x - cat.x;
      const dy = ctx.laserPos.y - cat.y;
      const dist = Math.hypot(dx, dy);

      if (cat.behavior !== 'chasing_laser') {
        cat.behavior = 'chasing_laser';
        cat.targetItemId = null;
        cat.pendingBehavior = null;
        cat.emoteText = '!';
        cat.emoteTimer = 0.8;
      }

      if (Math.abs(dx) > 1.5) cat.facing = dx >= 0 ? 'right' : 'left';

      if (dist > 4.2) {
        const step = Math.min(dist, 36 * dt);
        cat.x = Math.max(10, Math.min(90, cat.x + (dx / dist) * step));
        cat.y = Math.max(24, Math.min(90, cat.y + (dy / dist) * step));
        cat.jumpHeight = Math.abs(Math.sin(cat.animTime * 14)) * 1.4;
      } else {
        // Pounced on the laser dot!
        cat.jumpHeight = Math.abs(Math.sin(cat.animTime * 18)) * 2.4;
        if (cat.particleCooldown <= 0) {
          cat.particleCooldown = 0.55;
          events.push({
            kind: 'laser_catch',
            catId: cat.id,
            x: cat.x,
            y: Math.max(12, cat.y - 10),
            text: '✦',
            color: '#E59A38',
          });
        }
      }
      return cat;
    } else if (cat.behavior === 'chasing_laser') {
      // Laser turned off -> sit happily catching breath
      cat.behavior = 'idle';
      cat.jumpHeight = 0;
      cat.timer = 2.5;
      cat.emoteText = 'Mrrp~';
      cat.emoteTimer = 1.2;
      return cat;
    }

    // MOVEMENT BEHAVIORS: walking or zoomies
    if (cat.behavior === 'walking' || cat.behavior === 'zoomies') {
      // Keep destination synced if walking toward an item
      if (cat.targetItemId) {
        const liveItem = itemMap.get(cat.targetItemId);
        if (liveItem) {
          const meta = ITEM_META_MAP[liveItem.id];
          const synced = clampRoomPos({
            x: liveItem.x + meta.catOffset.dx,
            y: liveItem.y + meta.catOffset.dy,
          });
          cat.targetX = synced.x;
          cat.targetY = synced.y;
        }
      }

      const dx = cat.targetX - cat.x;
      const dy = cat.targetY - cat.y;
      const dist = Math.hypot(dx, dy);

      if (Math.abs(dx) > 0.8) cat.facing = dx >= 0 ? 'right' : 'left';

      if (dist > 1.6) {
        const moveDist = Math.min(dist, cat.speed * dt);
        cat.x += (dx / dist) * moveDist;
        cat.y += (dy / dist) * moveDist;

        // Parabolic jump arc when leaping onto Cat Tree or into Cardboard Box!
        if (
          (cat.pendingBehavior === 'perched' || cat.targetItemId === 'box') &&
          dist < 14
        ) {
          cat.jumpHeight = Math.sin((1 - dist / 14) * Math.PI) * 9.5;
        } else {
          // Grounded paw-trot micro hop so paws stay visually anchored to the floor shadow
          cat.jumpHeight = Math.abs(Math.sin(cat.animTime * (cat.behavior === 'zoomies' ? 16 : 11))) * (cat.behavior === 'zoomies' ? 1.8 : 0.9);
        }

        if (cat.particleCooldown <= 0) {
          cat.particleCooldown = cat.behavior === 'zoomies' ? 0.18 : 0.32;
          events.push({
            kind: 'paw_dust',
            catId: cat.id,
            x: cat.x + (cat.facing === 'right' ? -4 : 4),
            y: cat.y + 4,
            color: cat.behavior === 'zoomies' ? '#F4CE74' : '#DECAA2',
          });
        }
      } else {
        // Arrived! Transition into target behavior
        cat.x = cat.targetX;
        cat.y = cat.targetY;
        cat.jumpHeight = 0;

        const arrived = cat.pendingBehavior ?? 'idle';
        cat.behavior = arrived;
        cat.pendingBehavior = null;

        if (arrived === 'napping') {
          cat.timer = randRange(5.5, 9.0, rng);
          cat.particleCooldown = 1.0;
          if (cat.targetItemId) {
            events.push({
              kind: 'wiggle_item',
              catId: cat.id,
              itemId: cat.targetItemId,
              x: cat.x,
              y: cat.y,
            });
            cat.emoteText = ITEM_META_MAP[cat.targetItemId]?.reaction ?? 'Zzz~';
            cat.emoteTimer = 2.0;
          }
        } else if (arrived === 'perched') {
          cat.timer = randRange(7.5, 12, rng);
          cat.particleCooldown = 1.6;
          if (cat.targetItemId) {
            events.push({
              kind: 'wiggle_item',
              catId: cat.id,
              itemId: cat.targetItemId,
              x: cat.x,
              y: cat.y,
            });
          }
          cat.emoteText = 'King of the perch!';
          cat.emoteTimer = 2.0;
        } else if (arrived === 'eating' || arrived === 'drinking') {
          cat.timer = randRange(4.8, 6.8, rng);
          cat.particleCooldown = 0.7;
          // Face toward the bowl
          if (cat.targetItemId) {
            const it = itemMap.get(cat.targetItemId);
            if (it) cat.facing = it.x >= cat.x ? 'right' : 'left';
            events.push({
              kind: 'wiggle_item',
              catId: cat.id,
              itemId: cat.targetItemId,
              x: cat.x,
              y: cat.y,
            });
          }
        } else if (arrived === 'playing' || arrived === 'scratching') {
          cat.timer = randRange(5.0, 7.5, rng);
          cat.particleCooldown = 0.65;
          if (cat.targetItemId) {
            const it = itemMap.get(cat.targetItemId);
            if (it) cat.facing = it.x >= cat.x ? 'right' : 'left';
            events.push({
              kind: 'wiggle_item',
              catId: cat.id,
              itemId: cat.targetItemId,
              x: cat.x,
              y: cat.y,
            });
          }
        } else if (arrived === 'social_boop') {
          cat.timer = 3.2;
          cat.particleCooldown = 0.5;
          cat.emoteText = 'Boop! ♥';
          cat.emoteTimer = 2.2;
          events.push({
            kind: 'social_boop',
            catId: cat.id,
            x: cat.x,
            y: Math.max(12, cat.y - 10),
            text: '♥',
            color: '#E04F5F',
          });
        } else if (arrived === 'sniffing' || arrived === 'litter') {
          cat.timer = randRange(4.0, 6.0, rng);
          cat.particleCooldown = 0.9;
          if (cat.targetItemId) {
            events.push({
              kind: 'wiggle_item',
              catId: cat.id,
              itemId: cat.targetItemId,
              x: cat.x,
              y: cat.y,
            });
          }
        } else {
          cat.timer = randRange(1.6, 3.0, rng);
        }
      }
      return cat;
    }

    // STATIONARY / INTERACTIVE BEHAVIORS
    cat.timer -= dt;

    // Periodic cozy visual particles + synchronized item wiggles while using items!
    if (cat.particleCooldown <= 0) {
      if (cat.behavior === 'napping') {
        cat.particleCooldown = 1.45;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x + 5,
          y: Math.max(10, cat.y - 8),
          text: rng() < 0.5 ? 'Z' : 'z',
          color: '#6C84A8',
        });
      } else if (cat.behavior === 'eating') {
        cat.particleCooldown = 0.95;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x + (cat.facing === 'right' ? 6 : -6),
          y: Math.max(12, cat.y - 6),
          text: rng() < 0.5 ? '♥' : '✦',
          color: '#D96236',
        });
        if (cat.targetItemId) {
          events.push({ kind: 'wiggle_item', catId: cat.id, itemId: cat.targetItemId, x: cat.x, y: cat.y });
        }
      } else if (cat.behavior === 'drinking') {
        cat.particleCooldown = 0.9;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x + (cat.facing === 'right' ? 6 : -6),
          y: Math.max(12, cat.y - 6),
          text: '💧',
          color: '#4F98BF',
        });
        if (cat.targetItemId) {
          events.push({ kind: 'wiggle_item', catId: cat.id, itemId: cat.targetItemId, x: cat.x, y: cat.y });
        }
      } else if (cat.behavior === 'playing') {
        cat.particleCooldown = 0.85;
        cat.jumpHeight = 4.2;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x,
          y: Math.max(12, cat.y - 11),
          text: rng() < 0.5 ? '♪' : '★',
          color: '#E59A38',
        });
        if (cat.targetItemId) {
          events.push({ kind: 'wiggle_item', catId: cat.id, itemId: cat.targetItemId, x: cat.x, y: cat.y });
        }
      } else if (cat.behavior === 'scratching') {
        cat.particleCooldown = 0.8;
        cat.jumpHeight = 2.6;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x + (cat.facing === 'right' ? 5 : -5),
          y: Math.max(12, cat.y - 9),
          text: '✧',
          color: '#D96236',
        });
        if (cat.targetItemId) {
          events.push({ kind: 'wiggle_item', catId: cat.id, itemId: cat.targetItemId, x: cat.x, y: cat.y });
        }
      } else if (cat.behavior === 'sniffing' || cat.behavior === 'grooming' || cat.behavior === 'litter') {
        cat.particleCooldown = 1.4;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x,
          y: Math.max(12, cat.y - 10),
          text: cat.targetItemId === 'bonsai' ? '🌸' : '✨',
          color: '#5C825D',
        });
      } else if (cat.behavior === 'perched') {
        cat.particleCooldown = 2.1;
        events.push({
          kind: 'particle',
          catId: cat.id,
          x: cat.x + 4,
          y: Math.max(8, cat.y - 11),
          text: '♪',
          color: '#D96236',
        });
      }
    } else if (cat.jumpHeight > 0) {
      cat.jumpHeight = Math.max(0, cat.jumpHeight - 16 * dt);
    }

    if (cat.timer <= 0) {
      return pickNextAction(cat, cats, ctx.items, rng);
    }

    return cat;
  });

  return { cats: nextCats, events };
}
