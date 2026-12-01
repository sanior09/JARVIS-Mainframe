/**
 * J.A.R.V.I.S. Minecraft Companion - Advanced World & Station Skills (Group 2)
 * Farming, animal breeding, survival shelter blueprints, enchanting, brewing, and villager trading.
 */

const ORE_SPECS = [
    {
        key: 'any',
        label: 'แร่ทั่วไป (ถ่าน/เหล็ก/ทองแดง)',
        pattern: /(?:อะไรก็ได้|แร่อะไรก็ได้|แล้วแต่|ทุกแร่|ทุกชนิด|ทั้งหมด|รวมๆ|รวมกัน|\bany\b|\ball\b)/i,
        blockNames: ['coal_ore', 'deepslate_coal_ore', 'iron_ore', 'deepslate_iron_ore', 'copper_ore', 'deepslate_copper_ore']
    },
    {
        key: 'copper',
        label: 'ทองแดง',
        pattern: /(?:ทองแดง|\bcopper(?:_ore)?\b)/i,
        blockNames: ['copper_ore', 'deepslate_copper_ore']
    },
    {
        key: 'coal',
        label: 'ถ่าน',
        pattern: /(?:ถ่านหิน|ถ่าน|\bcoal(?:_ore)?\b)/i,
        blockNames: ['coal_ore', 'deepslate_coal_ore']
    },
    {
        key: 'iron',
        label: 'เหล็ก',
        pattern: /(?:เหล็ก|\biron(?:_ore|_ingot)?\b)/i,
        blockNames: ['iron_ore', 'deepslate_iron_ore']
    },
    {
        key: 'gold',
        label: 'ทอง',
        pattern: /(?:ทองคำ|แร่ทอง|ทอง|\bgold(?:_ore|_ingot)?\b)/i,
        blockNames: ['gold_ore', 'deepslate_gold_ore', 'nether_gold_ore']
    },
    {
        key: 'diamond',
        label: 'เพชร',
        pattern: /(?:เพชร|\bdiamond(?:_ore)?\b)/i,
        blockNames: ['diamond_ore', 'deepslate_diamond_ore']
    },
    {
        key: 'redstone',
        label: 'เรดสโตน',
        pattern: /(?:เรดสโตน|เรดสโตรน|\bredstone(?:_ore)?\b)/i,
        blockNames: ['redstone_ore', 'deepslate_redstone_ore']
    },
    {
        key: 'lapis',
        label: 'ลาพิส',
        pattern: /(?:ลาพิส|แลพิส|\blapis(?:_ore|_lazuli)?\b)/i,
        blockNames: ['lapis_ore', 'deepslate_lapis_ore']
    },
    {
        key: 'emerald',
        label: 'มรกต',
        pattern: /(?:มรกต|เอเมอรัลด์|\bemerald(?:_ore)?\b)/i,
        blockNames: ['emerald_ore', 'deepslate_emerald_ore']
    },
    {
        key: 'quartz',
        label: 'ควอตซ์',
        pattern: /(?:ควอตซ์|ควอทซ์|\b(?:nether_)?quartz(?:_ore)?\b)/i,
        blockNames: ['nether_quartz_ore']
    },
    {
        key: 'ancient_debris',
        label: 'เนเธอไรท์',
        pattern: /(?:เนเธอไรท์|เนเธอร์ไรท์|เศษโบราณ|\bancient_debris\b|\bnetherite\b)/i,
        blockNames: ['ancient_debris']
    }
];

function detectOreRequest(rawText = '') {
    const cleaned = String(rawText || '')
        .toLowerCase()
        .replace(/ฟักทอง/g, ' ')
        .trim();
    if (!cleaned) return null;
    for (const spec of ORE_SPECS) {
        if (spec.pattern.test(cleaned)) {
            return {
                key: spec.key,
                label: spec.label,
                blockNames: [...spec.blockNames]
            };
        }
    }
    return null;
}

function parseCancelOreReply(rawText = '') {
    const t = String(rawText || '').toLowerCase().trim();
    if (!t) return false;
    return /(?:ยกเลิก|ไม่ต้องแล้ว|ไม่ต้องขุด|ไม่เอาแล้ว|ไม่ขุดแล้ว|พอแล้ว|\bcancel\b|\bnevermind\b|\bnever mind\b)/i.test(t);
}

function createAdvancedSkills(deps) {
    const { bot, goals, getMcData, getStateFlags, setWorking } = deps;

    function isBusy() {
        const flags = getStateFlags ? getStateFlags() : {};
        return !!(flags.isWorking || flags.isGuarding);
    }

    async function gotoNear(pos, range = 2.5, timeoutMs = 15000) {
        if (!pos) throw new Error('Missing target position');
        await Promise.race([
            bot.pathfinder.goto(new goals.GoalNear(pos.x, pos.y, pos.z, range)),
            new Promise((_, reject) => setTimeout(() => reject(new Error('Pathfinding timeout')), timeoutMs))
        ]);
    }

    function ensureMcData() {
        const cur = getMcData ? getMcData() : null;
        if (cur) return cur;
        return require('minecraft-data')(bot.version);
    }

    async function farmCrops() {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) {
            bot.chat('กำลังทำภารกิจอื่นอยู่ครับเจ้านาย รอสักครู่นะครับ');
            return 'Busy';
        }
        setWorking(true);
        try {
            const cropToSeed = {
                wheat: { seed: 'wheat_seeds', maxAge: 7 },
                carrots: { seed: 'carrot', maxAge: 7 },
                potatoes: { seed: 'potato', maxAge: 7 },
                beetroots: { seed: 'beetroot_seeds', maxAge: 3 }
            };
            const maturePositions = bot.findBlocks({
                matching: (b) => {
                    if (!b || !cropToSeed[b.name]) return false;
                    return b.metadata >= cropToSeed[b.name].maxAge;
                },
                maxDistance: 18,
                count: 16
            });

            let harvested = 0;
            let replanted = 0;
            for (const p of maturePositions) {
                const block = bot.blockAt(p);
                if (!block || !cropToSeed[block.name]) continue;
                const info = cropToSeed[block.name];
                try {
                    await gotoNear(p, 2.5, 10000);
                    await bot.dig(block);
                    harvested += 1;

                    const seedItem = bot.inventory.items().find(i => i.name === info.seed);
                    const farmlandBelow = bot.blockAt(p.offset(0, -1, 0));
                    if (seedItem && farmlandBelow && farmlandBelow.name === 'farmland') {
                        await bot.equip(seedItem, 'hand');
                        const { Vec3 } = farmlandBelow.position.constructor;
                        await bot.placeBlock(farmlandBelow, new Vec3(0, 1, 0));
                        replanted += 1;
                    }
                } catch (e) {}
            }

            // Also plant empty farmland slots nearby if holding seeds
            const emptySoil = bot.findBlocks({
                matching: (b) => b && b.name === 'farmland',
                maxDistance: 12,
                count: 12
            });
            for (const soilPos of emptySoil) {
                const above = bot.blockAt(soilPos.offset(0, 1, 0));
                if (!above || above.name !== 'air') continue;
                const anySeed = bot.inventory.items().find(i =>
                    ['wheat_seeds', 'carrot', 'potato', 'beetroot_seeds'].includes(i.name)
                );
                if (!anySeed) break;
                try {
                    await gotoNear(soilPos, 2.5, 8000);
                    await bot.equip(anySeed, 'hand');
                    const soil = bot.blockAt(soilPos);
                    if (soil) {
                        const { Vec3 } = soil.position.constructor;
                        await bot.placeBlock(soil, new Vec3(0, 1, 0));
                        replanted += 1;
                    }
                } catch (e) {}
            }

            if (harvested === 0 && replanted === 0) {
                bot.chat('บริเวณรอบนี้ยังไม่มีแปลงผักที่โตเต็มที่หรือที่ดินว่างเลยครับเจ้านาย');
                return 'No mature crops nearby';
            }
            bot.chat(`จัดการแปลงเกษตรเรียบร้อยครับ เก็บเกี่ยวไป ${harvested} ต้น และปลูกเพิ่ม ${replanted} จุด`);
            return `Harvested ${harvested}, replanted ${replanted}`;
        } finally {
            setWorking(false);
        }
    }

    async function breedAnimals() {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) {
            bot.chat('กำลังทำภารกิจอื่นอยู่ครับเจ้านาย รอสักครู่นะครับ');
            return 'Busy';
        }
        setWorking(true);
        try {
            const foodMap = {
                cow: ['wheat'],
                sheep: ['wheat'],
                pig: ['carrot', 'potato', 'beetroot'],
                chicken: ['wheat_seeds', 'beetroot_seeds', 'melon_seeds', 'pumpkin_seeds']
            };
            const pos = bot.entity.position;
            const animals = Object.values(bot.entities || {})
                .filter(e => e && e.position && foodMap[String(e.name || '').toLowerCase()] && pos.distanceTo(e.position) <= 20)
                .sort((a, b) => pos.distanceTo(a.position) - pos.distanceTo(b.position));

            let fed = 0;
            for (const animal of animals.slice(0, 6)) {
                const kind = String(animal.name || '').toLowerCase();
                const accepted = foodMap[kind];
                const food = bot.inventory.items().find(i => accepted.includes(i.name));
                if (!food) continue;
                try {
                    await gotoNear(animal.position, 2.5, 8000);
                    await bot.equip(food, 'hand');
                    await bot.activateEntity(animal);
                    fed += 1;
                    await new Promise(r => setTimeout(r, 250));
                } catch (e) {}
            }

            if (fed === 0) {
                bot.chat('ไม่พบสัตว์เลี้ยงใกล้ๆ หรือไม่มีอาหารสำหรับผสมพันธุ์ (ข้าวสาลี/แครอท/เมล็ดพืช) ในกระเป๋าครับ');
                return 'No animals bred';
            }
            bot.chat(`ให้อาหารผสมพันธุ์สัตว์ไป ${fed} ตัวเรียบร้อยครับเจ้านาย`);
            return `Fed ${fed} animals for breeding`;
        } finally {
            setWorking(false);
        }
    }

    async function buildShelter(options = {}) {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) {
            bot.chat('กำลังทำภารกิจอื่นอยู่ครับเจ้านาย');
            return 'Busy';
        }
        setWorking(true);
        try {
            const cmdText = String(options?.text || '').toLowerCase();
            const isBuildMat = (item) => item && (
                item.name.endsWith('_planks') ||
                item.name === 'cobblestone' ||
                item.name === 'stone' ||
                item.name === 'cobbled_deepslate' ||
                item.name === 'bricks'
            );
            const countBuildBlocks = () => bot.inventory.items()
                .filter(isBuildMat)
                .reduce((sum, it) => sum + it.count, 0);

            const mc = ensureMcData();
            async function convertLogsToPlanks() {
                let total = countBuildBlocks();
                if (total >= 24) return total;
                const logs = bot.inventory.items().filter(it => it.name.endsWith('_log') || it.name.endsWith('_stem'));
                for (const logItem of logs) {
                    if (total >= 24) break;
                    const plankName = logItem.name.replace(/_(log|stem)$/, '_planks');
                    const plankMeta = mc.itemsByName?.[plankName];
                    if (!plankMeta) continue;
                    const recipes = bot.recipesFor(plankMeta.id, null, 1, null) || [];
                    if (recipes.length === 0) continue;
                    const craftsNeeded = Math.min(logItem.count, Math.ceil((24 - total) / 4));
                    if (craftsNeeded > 0) {
                        try {
                            await bot.craft(recipes[0], craftsNeeded, null);
                            total = countBuildBlocks();
                        } catch (e) {}
                    }
                }
                return total;
            }

            let totalBlocks = await convertLogsToPlanks();

            // Auto-gather missing materials (prefer trees since bare hands work; stone if explicitly requested + pickaxe available)
            if (totalBlocks < 24) {
                const wantStone = (cmdText.includes('หิน') || cmdText.includes('stone')) && !cmdText.includes('ไม้');
                const pickaxe = bot.inventory.items().find(it => it.name.includes('_pickaxe'));
                const useStone = wantStone && Boolean(pickaxe);

                const targetNames = useStone
                    ? ['stone', 'cobblestone', 'deepslate']
                    : ['oak_log', 'birch_log', 'spruce_log', 'jungle_log', 'acacia_log', 'dark_oak_log', 'mangrove_log', 'cherry_log'];
                const targetIds = targetNames.map(n => mc.blocksByName?.[n]?.id).filter(Boolean);
                const missingBlocks = 24 - totalBlocks;
                const missingUnits = useStone ? missingBlocks : Math.ceil(missingBlocks / 4);

                bot.chat(`รับทราบครับเจ้านาย! ตอนนี้วัสดุสร้างบ้านยังไม่พอ เดี๋ยวผมออกไป${useStone ? 'ขุดหิน' : 'ตัดไม้'}เพิ่มประมาณ ${missingUnits} ${useStone ? 'ก้อน' : 'ท่อน'} แล้วจะกลับมาสร้างกระท่อมให้ทันทีครับ`);

                const axe = bot.inventory.items().find(it => it.name.includes('_axe'));
                const gatherTool = useStone ? pickaxe : axe;
                let gathered = 0;
                let tries = 0;
                const maxTries = Math.max(missingUnits * 3, 12);

                while (totalBlocks < 24 && tries < maxTries) {
                    if (getStateFlags && !getStateFlags().isWorking) {
                        return 'Cancelled during material gathering';
                    }
                    tries += 1;
                    const block = bot.findBlock({ matching: targetIds, maxDistance: 36 });
                    if (!block) break;
                    try {
                        await gotoNear(block.position, 2.5, 10000);
                        if (gatherTool) {
                            try { await bot.equip(gatherTool, 'hand'); } catch (e) {}
                        }
                        await bot.lookAt(block.position.offset(0.5, 0.5, 0.5));
                        await bot.dig(block);
                        gathered += 1;
                        await gotoNear(block.position, 0.8, 3000).catch(() => {});
                        await new Promise(r => setTimeout(r, 200));
                        totalBlocks = await convertLogsToPlanks();
                    } catch (e) {
                        await new Promise(r => setTimeout(r, 200));
                    }
                }
                totalBlocks = await convertLogsToPlanks();
                if (gathered === 0 && totalBlocks < 24) {
                    const logCount = bot.inventory.items()
                        .filter(it => it.name.endsWith('_log') || it.name.endsWith('_stem'))
                        .reduce((sum, it) => sum + it.count, 0);
                    bot.chat(`ไม่พบ${useStone ? 'หิน' : 'ต้นไม้'}ใกล้ๆ ในระยะ 36 บล็อกครับ ตอนนี้มีบล็อกรวม ${totalBlocks} ก้อน (ซุง ${logCount} ท่อน) ยังไม่พอ 24 บล็อกครับเจ้านาย`);
                    return `Insufficient building blocks (${totalBlocks}/24)`;
                }
            } else {
                bot.chat('รับทราบครับเจ้านาย! กำลังเลือกพื้นที่เรียบและเริ่มสร้างกระท่อมให้ครับ');
            }

            if (totalBlocks < 24) {
                const logCount = bot.inventory.items()
                    .filter(it => it.name.endsWith('_log') || it.name.endsWith('_stem'))
                    .reduce((sum, it) => sum + it.count, 0);
                bot.chat(`ตอนนี้มีบล็อกก่อสร้างรวม ${totalBlocks} ก้อน (ซุง ${logCount} ท่อน) ต้องมีไม้แปรรูป (Planks) หรือหินรวมอย่างน้อย 24 บล็อก (หรือซุงอย่างน้อย 6 ท่อน) ถึงจะสร้างกระท่อมได้ครับเจ้านาย`);
                return `Insufficient building blocks (${totalBlocks}/24)`;
            }

            const center = bot.entity.position.floored();
            const Vec3 = center.constructor;
            const replaceables = new Set(['air', 'cave_air', 'short_grass', 'grass', 'tall_grass', 'fern', 'large_fern', 'dead_bush', 'snow', 'dandelion', 'poppy']);
            const isPassable = (b) => b && replaceables.has(b.name);
            const isSolid = (b) => b && !replaceables.has(b.name) && b.name !== 'water' && b.name !== 'lava';

            // Pick best nearby candidate site across directions and ±1..±2 surface elevation (handles slopes/riverbanks)
            const baseOffsets = [
                [4, 0], [-4, 0], [0, 4], [0, -4], [3, 3], [-3, 3], [3, -3]
            ];
            const candidates = [];
            for (const [ox, oz] of baseOffsets) {
                for (let oy = -2; oy <= 2; oy++) {
                    const testCenter = center.offset(ox, oy, oz);
                    const ground = bot.blockAt(testCenter.offset(0, -1, 0));
                    const airHere = bot.blockAt(testCenter);
                    if (isSolid(ground) && isPassable(airHere)) {
                        candidates.push(testCenter);
                        break;
                    }
                }
            }
            if (candidates.length === 0) {
                candidates.push(center.offset(4, 0, 0));
            }
            let origin = candidates[0];
            let bestScore = -999;
            for (const cand of candidates) {
                let score = 0;
                for (let dx = -1; dx <= 1; dx++) {
                    for (let dz = -1; dz <= 1; dz++) {
                        const floor = bot.blockAt(cand.offset(dx, -1, dz));
                        const space0 = bot.blockAt(cand.offset(dx, 0, dz));
                        const space1 = bot.blockAt(cand.offset(dx, 1, dz));
                        if (isSolid(floor)) score += 2;
                        if (floor && (floor.name === 'water' || floor.name === 'lava')) score -= 10;
                        if (isPassable(space0)) score += 1;
                        if (isPassable(space1)) score += 1;
                    }
                }
                if (score > bestScore) {
                    bestScore = score;
                    origin = cand;
                }
            }

            let placed = 0;
            const faceOffsets = [
                { d: new Vec3(0, -1, 0), f: new Vec3(0, 1, 0) },
                { d: new Vec3(-1, 0, 0), f: new Vec3(1, 0, 0) },
                { d: new Vec3(1, 0, 0), f: new Vec3(-1, 0, 0) },
                { d: new Vec3(0, 0, -1), f: new Vec3(0, 0, 1) },
                { d: new Vec3(0, 0, 1), f: new Vec3(0, 0, -1) }
            ];

            // Simple 3x3 walls (height 2, door gap at x=origin.x-1, z=origin.z)
            for (let dy = 0; dy <= 2; dy++) {
                for (let dx = -1; dx <= 1; dx++) {
                    for (let dz = -1; dz <= 1; dz++) {
                        const isEdge = Math.abs(dx) === 1 || Math.abs(dz) === 1;
                        if (dy < 2 && !isEdge) continue;
                        if (dy < 2 && dx === -1 && dz === 0) continue; // Doorway facing player side

                        const targetPos = origin.offset(dx, dy, dz);
                        const existing = bot.blockAt(targetPos);
                        if (!existing) continue;
                        if (!isPassable(existing)) continue;

                        if (existing.name !== 'air' && existing.name !== 'cave_air') {
                            try {
                                await gotoNear(targetPos, 3.5, 4000);
                                await bot.dig(existing);
                            } catch (e) {}
                        }

                        // Find any solid adjacent reference block to place against
                        let sideRef = null;
                        let faceVec = null;
                        for (const opt of faceOffsets) {
                            const refBlock = bot.blockAt(targetPos.plus(opt.d));
                            if (isSolid(refBlock)) {
                                sideRef = refBlock;
                                faceVec = opt.f;
                                break;
                            }
                        }
                        if (!sideRef) continue;

                        const mat = bot.inventory.items().find(isBuildMat);
                        if (!mat) break;

                        try {
                            await gotoNear(targetPos, 3.5, 6000);
                            // Step out if bot overlaps targetPos
                            const botPos = bot.entity.position.floored();
                            if (botPos.x === targetPos.x && botPos.z === targetPos.z && Math.abs(botPos.y - targetPos.y) <= 1) {
                                await gotoNear(origin.offset(-3, 0, 0), 1.5, 3000);
                            }
                            await bot.equip(mat, 'hand');
                            await bot.placeBlock(sideRef, faceVec);
                            placed += 1;
                        } catch (e) {}
                    }
                }
            }

            if (placed === 0) {
                bot.chat('พื้นที่ตรงนี้ไม่ค่อยเรียบหรือวางบล็อกไม่ได้ ลองขยับไปที่โล่งๆ แล้วสั่งใหม่อีกทีนะครับ');
                return 'Failed to place shelter blocks';
            }
            bot.chat(`ก่อสร้างที่พักฉุกเฉินเสร็จเรียบร้อยครับ วางไปทั้งหมด ${placed} บล็อก`);
            return `Built shelter (${placed} blocks)`;
        } finally {
            setWorking(false);
        }
    }

    async function huntFood(targetKw = '') {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) {
            bot.chat('กำลังทำภารกิจอื่นอยู่ครับเจ้านาย รอสักครู่นะครับ');
            return 'Busy';
        }
        setWorking(true);
        try {
            const q = String(targetKw || '').toLowerCase();
            let allowed = ['cow', 'pig', 'chicken', 'sheep', 'rabbit'];
            let animalLabel = 'สัตว์เพื่อทำอาหาร';
            if (q.includes('วัว') || q.includes('cow')) {
                allowed = ['cow'];
                animalLabel = 'วัว';
            } else if (q.includes('หมู') || q.includes('pig')) {
                allowed = ['pig'];
                animalLabel = 'หมู';
            } else if (q.includes('ไก่') || q.includes('chicken')) {
                allowed = ['chicken'];
                animalLabel = 'ไก่';
            } else if (q.includes('แกะ') || q.includes('sheep')) {
                allowed = ['sheep'];
                animalLabel = 'แกะ';
            }

            const targets = Object.values(bot.entities)
                .filter(e => e && e.position && allowed.includes(String(e.name || '').toLowerCase()))
                .sort((a, b) => a.position.distanceTo(bot.entity.position) - b.position.distanceTo(bot.entity.position))
                .filter(e => e.position.distanceTo(bot.entity.position) <= 40)
                .slice(0, 3);

            if (targets.length === 0) {
                bot.chat(`ไม่พบ${animalLabel}ในระยะ 40 บล็อกเลยครับเจ้านาย`);
                return `No ${animalLabel} nearby`;
            }
            bot.chat(`รับทราบครับเจ้านาย! กำลังออกไปล่า${animalLabel}มาให้ครับ`);

            const tierScore = (name) => {
                const tierOrder = ['netherite', 'diamond', 'iron', 'stone', 'golden', 'wooden'];
                const idx = tierOrder.findIndex(k => name.includes(k));
                return (name.includes('_sword') ? 100 : 0) + (idx >= 0 ? (10 - idx) : 0);
            };
            const weapon = bot.inventory.items()
                .filter(it => it.name.includes('_sword') || it.name.includes('_axe'))
                .sort((a, b) => tierScore(b.name) - tierScore(a.name))[0];
            if (weapon) {
                try { await bot.equip(weapon, 'hand'); } catch (e) {}
            }

            let hunted = 0;
            const startedAt = Date.now();
            for (const mob of targets) {
                if (!mob.isValid || (Date.now() - startedAt) > 16000) continue;
                let lastPos = mob.position.clone();
                try {
                    for (let swing = 0; swing < 6; swing++) {
                        if (!mob.isValid || (Date.now() - startedAt) > 16000) break;
                        lastPos = mob.position.clone();
                        const dist = bot.entity.position.distanceTo(mob.position);
                        if (dist > 3.2) {
                            await gotoNear(mob.position, 2.2, 4000);
                        }
                        if (!mob.isValid) break;
                        await bot.lookAt(mob.position.offset(0, 0.7, 0));
                        bot.attack(mob);
                        await new Promise(r => setTimeout(r, 500));
                    }
                    if (!mob.isValid) {
                        hunted += 1;
                        // Wait briefly for loot drop spawn, then pick up nearest item drop
                        await new Promise(r => setTimeout(r, 350));
                        const dropItem = bot.nearestEntity(e => e && e.name === 'item' && e.position && e.position.distanceTo(lastPos) <= 6.5);
                        const pickupPos = dropItem ? dropItem.position : lastPos;
                        await gotoNear(pickupPos, 0.8, 3500).catch(() => {});
                    }
                } catch (e) {}
            }

            if (hunted === 0) {
                bot.chat(`ไล่ตาม${animalLabel}ไม่ทันครับเจ้านาย`);
                return `Failed to hunt ${animalLabel}`;
            }
            bot.chat(`ล่า${animalLabel}เสร็จแล้ว ${hunted} ตัว เก็บเสบียงเข้ากระเป๋าแล้วครับเจ้านาย!`);
            return `Hunted ${hunted} ${animalLabel}`;
        } finally {
            setWorking(false);
        }
    }

    async function enchantGear(targetKw = '') {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) return 'Busy';
        setWorking(true);
        let tableWin = null;
        try {
            const tableBlock = bot.findBlock({
                matching: b => b && b.name === 'enchanting_table',
                maxDistance: 24
            });
            if (!tableBlock) {
                bot.chat('ไม่พบ Enchanting Table ในระยะ 24 บล็อกครับเจ้านาย');
                return 'No enchanting table nearby';
            }
            const lapis = bot.inventory.items().find(i => i.name === 'lapis_lazuli');
            if (!lapis) {
                bot.chat('ในกระเป๋าไม่มี Lapis Lazuli สำหรับ Enchant เลยครับ');
                return 'Missing lapis_lazuli';
            }
            const kw = String(targetKw || '').toLowerCase();
            const gear = bot.inventory.items().find(i => {
                const n = i.name.toLowerCase();
                if (kw && n.includes(kw)) return true;
                return n.includes('sword') || n.includes('pickaxe') || n.includes('axe') || n.includes('bow') ||
                    n.includes('helmet') || n.includes('chestplate') || n.includes('leggings') || n.includes('boots');
            });
            if (!gear) {
                bot.chat('ไม่พบอาวุธ อุปกรณ์ หรือเกราะที่พร้อมนำมา Enchant ในกระเป๋าครับ');
                return 'No gear to enchant';
            }

            await gotoNear(tableBlock.position, 2.5, 12000);
            tableWin = await bot.openEnchantmentTable(tableBlock);
            await tableWin.putTargetItem(gear);
            await tableWin.putLapis(lapis);

            const readyWait = new Promise((resolve) => {
                if (tableWin.enchantments?.[0]?.level >= 0) return resolve();
                tableWin.once('ready', resolve);
                setTimeout(resolve, 2500);
            });
            await readyWait;

            const xpLevel = bot.experience?.level ?? 0;
            let chosenSlot = -1;
            for (let idx = 2; idx >= 0; idx--) {
                const opt = tableWin.enchantments[idx];
                if (opt && opt.level > 0 && opt.level <= xpLevel) {
                    chosenSlot = idx;
                    break;
                }
            }
            if (chosenSlot < 0) {
                await tableWin.takeTargetItem();
                bot.chat(`เลเวล XP ของผมตอนนี้ (${xpLevel}) ยังไม่พอ Enchant ${gear.name} ครับเจ้านาย`);
                return `Insufficient XP (${xpLevel})`;
            }

            const resultItem = await tableWin.enchant(chosenSlot);
            await tableWin.takeTargetItem();
            bot.chat(`Enchant ${resultItem?.name || gear.name} เรียบร้อยแล้วครับเจ้านาย!`);
            return `Enchanted ${resultItem?.name || gear.name} (slot ${chosenSlot + 1})`;
        } catch (err) {
            bot.chat(`Enchant ยังไม่สำเร็จครับ: ${err.message}`);
            return `Enchant error: ${err.message}`;
        } finally {
            try { if (tableWin) tableWin.close(); } catch (e) {}
            setWorking(false);
        }
    }

    async function brewPotion(targetKw = '') {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) return 'Busy';
        setWorking(true);
        let standWin = null;
        try {
            const standBlock = bot.findBlock({
                matching: b => b && b.name === 'brewing_stand',
                maxDistance: 24
            });
            if (!standBlock) {
                bot.chat('ไม่พบ Brewing Stand (แท่นปรุงยา) ในระยะ 24 บล็อกครับเจ้านาย');
                return 'No brewing stand nearby';
            }
            await gotoNear(standBlock.position, 2.5, 12000);
            standWin = await bot.openBlock(standBlock);

            const blazeFuel = bot.inventory.items().find(i => i.name === 'blaze_powder');
            if (blazeFuel && !standWin.slots[4]) {
                await standWin.deposit(blazeFuel.type, null, 1, 4).catch(() => {});
            }
            const bottle = bot.inventory.items().find(i => i.name === 'potion');
            if (bottle) {
                for (let slot = 0; slot < 3; slot++) {
                    if (!standWin.slots[slot]) {
                        await standWin.deposit(bottle.type, bottle.metadata, 1, slot).catch(() => {});
                        break;
                    }
                }
            }
            const kw = String(targetKw || '').toLowerCase();
            const ingredients = ['nether_wart', 'sugar', 'golden_carrot', 'glistering_melon_slice', 'magma_cream', 'redstone', 'glowstone_dust', 'gunpowder'];
            const ingItem = bot.inventory.items().find(i => (kw && i.name.includes(kw)) || ingredients.includes(i.name));
            if (ingItem && !standWin.slots[3]) {
                await standWin.deposit(ingItem.type, null, 1, 3).catch(() => {});
                bot.chat(`ใส่ส่วนผสม ${ingItem.name} ลงแท่นปรุงยาให้แล้วครับ รอสักครู่ยาจะเสร็จ`);
                return `Started brewing with ${ingItem.name}`;
            }

            bot.chat('เปิดแท่นปรุงยาแล้ว แต่ยังขาดขวดยา (Water/Awkward Potion) หรือวัตถุดิบปรุงยาในกระเป๋าครับเจ้านาย');
            return 'Missing potion bottles or ingredients';
        } catch (err) {
            bot.chat(`ใช้งานแท่นปรุงยาไม่สำเร็จ: ${err.message}`);
            return `Brew error: ${err.message}`;
        } finally {
            try { if (standWin) standWin.close(); } catch (e) {}
            setWorking(false);
        }
    }

    async function tradeVillager(targetKw = '') {
        if (!bot.entity) return 'Not spawned';
        if (isBusy()) return 'Busy';
        setWorking(true);
        let villagerWin = null;
        try {
            const pos = bot.entity.position;
            const villager = Object.values(bot.entities || {})
                .filter(e => e && e.position && String(e.name || '').toLowerCase() === 'villager')
                .sort((a, b) => pos.distanceTo(a.position) - pos.distanceTo(b.position))[0];

            if (!villager || pos.distanceTo(villager.position) > 24) {
                bot.chat('ไม่พบ Villager ในระยะ 24 บล็อกครับเจ้านาย');
                return 'No villager nearby';
            }

            await gotoNear(villager.position, 2.5, 12000);
            villagerWin = await bot.openVillager(villager);
            await new Promise((resolve) => {
                if (villagerWin.trades && villagerWin.trades.length > 0) return resolve();
                villagerWin.once('ready', resolve);
                setTimeout(resolve, 2500);
            });

            const trades = villagerWin.trades || [];
            if (trades.length === 0) {
                bot.chat('Villager คนนี้ยังไม่มีรายการแลกเปลี่ยนครับ');
                return 'Villager has no trades';
            }

            const kw = String(targetKw || '').toLowerCase();
            let chosenIdx = -1;
            for (let i = 0; i < trades.length; i++) {
                const tr = trades[i];
                if (!tr || tr.tradeDisabled) continue;
                const in1 = tr.inputItem1;
                const hasIn1 = in1 && bot.inventory.count(in1.type) >= in1.count;
                const in2 = tr.hasItem2 ? tr.inputItem2 : null;
                const hasIn2 = !in2 || bot.inventory.count(in2.type) >= in2.count;
                if (!hasIn1 || !hasIn2) continue;
                const outName = String(tr.outputItem?.name || '').toLowerCase();
                if (!kw || outName.includes(kw)) {
                    chosenIdx = i;
                    break;
                }
            }

            if (chosenIdx < 0) {
                const summary = trades.slice(0, 3)
                    .map(t => `${t.inputItem1?.count || '?'}x${t.inputItem1?.name || '?'} -> ${t.outputItem?.name || '?'}`)
                    .join(', ');
                bot.chat(`ของในตัวไม่พอเทรดครับ รายการของชาวบ้านมี: ${summary}`);
                return 'Insufficient trade items';
            }

            const picked = trades[chosenIdx];
            await bot.trade(villagerWin, chosenIdx, 1);
            bot.chat(`เทรดกับ Villager สำเร็จ ได้ ${picked.outputItem?.name || 'ของ'} มาแล้วครับเจ้านาย!`);
            return `Traded for ${picked.outputItem?.name || 'item'}`;
        } catch (err) {
            bot.chat(`เทรดกับ Villager ไม่สำเร็จ: ${err.message}`);
            return `Trade error: ${err.message}`;
        } finally {
            try { if (villagerWin) villagerWin.close(); } catch (e) {}
            setWorking(false);
        }
    }

    return {
        ensureMcData,
        farmCrops,
        breedAnimals,
        buildShelter,
        huntFood,
        enchantGear,
        brewPotion,
        tradeVillager
    };
}

module.exports = { createAdvancedSkills, ORE_SPECS, detectOreRequest, parseCancelOreReply };
