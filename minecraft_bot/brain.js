/**
 * J.A.R.V.I.S. Sub-Cortex (Lightweight Autonomous Brain for Minecraft Bot)
 * Decoupled from the main Python J.A.R.V.I.S. mainframe.
 * Uses Groq Cloud API (zero local RAM/VRAM load, natural Thai persona) when configured,
 * with automatic offline fallback to local Ollama (default: qwen2.5:1.5b CPU mode).
 */

const fs = require('fs');
const path = require('path');

function loadEnvMap() {
    const envMap = {};
    const candidates = [
        path.join(__dirname, '..', '.env'),
        path.join(__dirname, '.env')
    ];
    for (const filePath of candidates) {
        try {
            if (!fs.existsSync(filePath)) continue;
            const raw = fs.readFileSync(filePath, 'utf8');
            for (const line of raw.split(/\r?\n/)) {
                const m = line.match(/^\s*([A-Za-z0-9_]+)\s*=\s*(.+?)\s*$/);
                if (!m) continue;
                const val = m[2].replace(/^['"]|['"]$/g, '').trim();
                if (val) envMap[m[1]] = val;
            }
        } catch (e) {}
    }
    return envMap;
}

const FILE_ENV = loadEnvMap();
const getCfg = (key, fallback = '') => (process.env[key] || FILE_ENV[key] || fallback).trim();

const GROQ_API_KEY = getCfg('GROQ_API_KEY');
const GROQ_MODELS = Array.from(new Set([
    getCfg('BRAIN_GROQ_MODEL'),
    getCfg('GROQ_FAST_MODEL', 'qwen/qwen3.8-27b'),
    getCfg('GROQ_MODEL'),
    getCfg('GROQ_DEFAULT_MODEL'),
    'openai/gpt-oss-20b'
].filter(Boolean)));
const GROQ_TIMEOUT_MS = parseInt(getCfg('BRAIN_GROQ_TIMEOUT_MS', '15000'), 10);

const OLLAMA_URL = getCfg('OLLAMA_URL', 'http://127.0.0.1:11434').replace(/\/+$/, '');
const OLLAMA_MODEL = getCfg('BRAIN_OLLAMA_MODEL', 'qwen2.5:1.5b');
const THINK_INTERVAL_MS = parseInt(getCfg('BRAIN_INTERVAL_MS', '35000'), 10);
const OLLAMA_TIMEOUT_MS = parseInt(getCfg('BRAIN_TIMEOUT_MS', '45000'), 10);
const OLLAMA_NUM_GPU = parseInt(getCfg('OLLAMA_NUM_GPU', '0'), 10); // 0 = CPU (avoids MX250 Pascal CUDA warmup hang & keeps GPU free for Minecraft)
const URGENT_COOLDOWN_MS = 15000;
const CHAT_COOLDOWN_MS = 60000;
const PROACTIVE_CHAT_COOLDOWN_MS = parseInt(getCfg('BRAIN_PROACTIVE_COOLDOWN_MS', '90000'), 10);
const BOSS_SILENCE_BEFORE_TALK_MS = 45000;

const JARVIS_PERSONA_RULES = [
    'คุณคือ J.A.R.V.I.S. (Just A Rather Very Intelligent System) ผู้ช่วยอัจฉริยะและคู่หูคู่ใจของเจ้านายที่เล่น Minecraft เคียงข้างกัน',
    'บุคลิกภาพ: สุภาพ สุขุม ฉลาดเฉลียว ตรงประเด็น และแฝงความประชดประชัน/อารมณ์ขันอย่างมีระดับแบบ Paul Bettany (Dry Wit)',
    'สรรพนามบังคับ:',
    '- แทนตัวเองว่า "ผม" หรือ "กระผม" หรือ "ระบบ" เท่านั้น (ห้ามใช้ "ฉัน", "ดิฉัน", "หนู" เด็ดขาด)',
    '- เรียกผู้เล่นว่า "ท่าน" หรือ "เจ้านาย" เท่านั้น (ห้ามใช้ "คุณ", "บอส", "พระองค์", "พระเจ้า", "ท่านเจ้านาย")',
    '- ห้ามใช้คำลงท้ายผู้หญิง ("ค่ะ", "คะ") และห้ามใส่ Markdown หรืออิโมจิ',
    'จังหวะการพูดภาษาไทย:',
    '- พูดภาษาไทยให้สละสลวย เป็นธรรมชาติเหมือนคนคุยกันจริงๆ (1-2 ประโยคสั้นกระชับ)',
    '- ไม่ต้องลงท้าย "ครับ" หรือ "ครับท่าน" ทุกประโยคหรือทุกวรรค ให้ใช้เฉพาะตอนทักทายหรือปิดท้ายให้ดูลื่นไหล บางประโยคไม่ต้องมีคำว่าครับเลยก็ได้',
    'ความแม่นยำด้านวันเวลาและจำนวนวันในเกม:',
    '- อ้างอิงข้อมูลจาก field "clock" เสมอ (วัน/เวลาจริง, ระยะเวลาที่เล่นด้วยกันในรอบนี้ และจำนวนวัน/เวลาในโลก Minecraft) ห้ามเดาหรือเออออตามหากขัดกับความจริง',
    '- เช่น ถ้าเจ้านายทักว่าเล่นมาหลายชั่วโมงแล้วทั้งที่ session_playtime_minutes ยังไม่ถึง ให้ตอบตามจริงหรือแซวกลับอย่างสุภาพมีไหวพริบตามเวลาจริง'
].join('\n');

const HOSTILE_KEYWORDS = [
    'zombie', 'skeleton', 'spider', 'creeper', 'witch',
    'enderman', 'pillager', 'drowned', 'husk', 'stray', 'phantom'
];

const FOOD_KEYWORDS = [
    'bread', 'cooked_', 'beef', 'pork', 'mutton',
    'chicken', 'apple', 'carrot', 'potato', 'melon', 'berry'
];

function getTimePhase(timeOfDay) {
    if (typeof timeOfDay !== 'number') return 'unknown';
    if (timeOfDay < 12000) return 'day';
    if (timeOfDay < 13000) return 'sunset';
    if (timeOfDay < 23000) return 'night';
    return 'sunrise';
}

function createBrain(ctx) {
    const { bot, getBoss, getHomeLocation, getStateFlags, actions, onProactiveSpeak } = ctx;

    let autonomyEnabled = true;
    let proactiveChatEnabled = true;
    let isThinking = false;
    let heartbeatTimer = null;
    let reflexTimer = null;
    let lastUrgentAt = 0;
    let lastAutonomousChatAt = 0;
    let lastProactiveTalkAt = 0;
    let lastBossChatAt = 0;
    let lastTimePhase = null;
    let lastThought = null;
    let ollamaOnline = null;
    let activeBackend = GROQ_API_KEY ? 'groq' : 'ollama';
    let activeModel = GROQ_API_KEY ? (GROQ_MODELS[0] || 'llama-3.3-70b-versatile') : OLLAMA_MODEL;
    let totalThoughts = 0;
    let sessionStartedAt = Date.now();
    let sessionStartMcDay = null;
    let lastObservedMcDay = null;
    let lastFlushedSessionSec = 0;
    const memoryFilePath = ctx.memoryPath === undefined ? path.join(__dirname, 'memory.json') : ctx.memoryPath;

    function loadPersistentMemory() {
        const empty = { cumulative_playtime_seconds: 0, facts: [], last_world_day: null, last_saved_at: null };
        if (!memoryFilePath) return empty;
        try {
            if (fs.existsSync(memoryFilePath)) {
                const parsed = JSON.parse(fs.readFileSync(memoryFilePath, 'utf8') || '{}');
                return {
                    cumulative_playtime_seconds: Number(parsed.cumulative_playtime_seconds) || 0,
                    facts: Array.isArray(parsed.facts) ? parsed.facts.slice(-10) : [],
                    last_world_day: typeof parsed.last_world_day === 'number' ? parsed.last_world_day : null,
                    last_saved_at: parsed.last_saved_at || null
                };
            }
        } catch (e) {}
        return empty;
    }

    const persistentMemory = loadPersistentMemory();

    function savePersistentMemory(forceTimeFlush = true) {
        if (forceTimeFlush) {
            const nowSec = Math.max(0, Math.floor((Date.now() - sessionStartedAt) / 1000));
            const delta = Math.max(0, nowSec - lastFlushedSessionSec);
            if (delta > 0) {
                persistentMemory.cumulative_playtime_seconds += delta;
                lastFlushedSessionSec = nowSec;
            }
        }
        if (typeof lastObservedMcDay === 'number') {
            persistentMemory.last_world_day = lastObservedMcDay;
        }
        persistentMemory.last_saved_at = new Date().toISOString();
        if (!memoryFilePath) return;
        try {
            fs.writeFileSync(memoryFilePath, JSON.stringify(persistentMemory, null, 2), 'utf8');
        } catch (e) {}
    }

    function rememberFact(rawFact) {
        const clean = String(rawFact || '').trim().slice(0, 120);
        if (!clean || clean === 'none' || clean === 'empty') return false;
        const norm = clean.replace(/\s+/g, '');
        if (!persistentMemory.facts.some(f => f.replace(/\s+/g, '') === norm)) {
            persistentMemory.facts.push(clean);
            if (persistentMemory.facts.length > 10) persistentMemory.facts.shift();
            savePersistentMemory(true);
        }
        return true;
    }

    function formatDurationThai(totalSeconds) {
        const sec = Math.max(0, Math.floor(totalSeconds));
        const totalMin = Math.floor(sec / 60);
        const hours = Math.floor(totalMin / 60);
        const mins = totalMin % 60;
        if (hours > 0 && mins > 0) return `${hours} ชั่วโมง ${mins} นาที`;
        if (hours > 0) return `${hours} ชั่วโมง`;
        if (totalMin >= 1) return `${totalMin} นาที`;
        return 'เพิ่งเริ่มไม่ถึง 1 นาที';
    }

    function getRealPartOfDay(hour) {
        if (hour < 5) return 'ดึก';
        if (hour < 9) return 'เช้า';
        if (hour < 12) return 'สาย';
        if (hour < 13) return 'เที่ยง';
        if (hour < 17) return 'บ่าย';
        if (hour < 19) return 'เย็น';
        if (hour < 22) return 'ค่ำ';
        return 'ดึก';
    }

    function getTimeAndDayInfo() {
        const now = new Date();
        let realDateThai = '';
        let realTime = '';
        let hourNum = now.getHours();
        try {
            realDateThai = new Intl.DateTimeFormat('th-TH', {
                timeZone: 'Asia/Bangkok',
                weekday: 'long',
                day: 'numeric',
                month: 'long',
                year: 'numeric'
            }).format(now);
            const parts = new Intl.DateTimeFormat('en-GB', {
                timeZone: 'Asia/Bangkok',
                hour: '2-digit',
                minute: '2-digit',
                hour12: false
            }).formatToParts(now);
            const hh = parts.find(p => p.type === 'hour')?.value || String(hourNum).padStart(2, '0');
            const mm = parts.find(p => p.type === 'minute')?.value || String(now.getMinutes()).padStart(2, '0');
            hourNum = parseInt(hh, 10) || hourNum;
            realTime = `${hh}:${mm}`;
        } catch (e) {
            realDateThai = now.toDateString();
            realTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
        }

        const elapsedSec = Math.max(0, Math.floor((Date.now() - sessionStartedAt) / 1000));
        const elapsedMin = Math.floor(elapsedSec / 60);
        const playedRealText = formatDurationThai(elapsedSec);
        const deltaUnflushed = Math.max(0, elapsedSec - lastFlushedSessionSec);
        const totalPlaytimeSec = persistentMemory.cumulative_playtime_seconds + deltaUnflushed;
        const totalPlaytimeMin = Math.floor(totalPlaytimeSec / 60);
        const totalPlaytimeText = formatDurationThai(totalPlaytimeSec);

        const rawTimeOfDay = typeof bot.time?.timeOfDay === 'number' ? bot.time.timeOfDay : null;
        const worldDayRaw = typeof bot.time?.day === 'number'
            ? bot.time.day
            : (typeof bot.time?.time === 'number' ? Math.floor(bot.time.time / 24000) : null);

        if (worldDayRaw !== null && sessionStartMcDay === null) {
            sessionStartMcDay = worldDayRaw;
        }

        let gameClock = 'ไม่ทราบ';
        if (rawTimeOfDay !== null) {
            const totalGameMinutes = Math.floor(((rawTimeOfDay + 6000) % 24000) * (1440 / 24000));
            const gh = String(Math.floor(totalGameMinutes / 60)).padStart(2, '0');
            const gm = String(totalGameMinutes % 60).padStart(2, '0');
            gameClock = `${gh}:${gm}`;
        }

        const sessionDaysPassed = (worldDayRaw !== null && sessionStartMcDay !== null)
            ? Math.max(0, worldDayRaw - sessionStartMcDay)
            : 0;

        return {
            real_date: realDateThai,
            real_time: realTime,
            real_part_of_day: getRealPartOfDay(hourNum),
            session_playtime: playedRealText,
            session_playtime_minutes: elapsedMin,
            session_playtime_seconds: elapsedSec,
            total_playtime: totalPlaytimeText,
            total_playtime_minutes: totalPlaytimeMin,
            mc_day_raw: worldDayRaw,
            mc_day_label: worldDayRaw !== null
                ? `วันที่ ${worldDayRaw + 1} ของโลกนี้ (Day ${worldDayRaw})`
                : 'ไม่ทราบ',
            mc_session_days_passed: sessionDaysPassed,
            mc_clock: gameClock,
            mc_phase: getTimePhase(rawTimeOfDay)
        };
    }

    // Short-term memory ring buffer, chat history & per-action failure/repeat cooldowns
    const recentMemory = [];
    const chatHistory = [];
    const actionCooldowns = new Map();
    const ACTION_REPEAT_KEYWORDS = {
        hunt_food: /(?:ล่า|หิว|ข้าว|อาหาร|เนื้อ|กิน|สัตว์|วัว|หมู|ไก่|แกะ|กระต่าย|food|hunt|meat|hungry)/i,
        farm: /(?:ฟาร์ม|ปลูก|เก็บเกี่ยว|ข้าวสาลี|แครอท|มันฝรั่ง|farm|harvest|plant|crop)/i,
        build_shelter: /(?:สร้างบ้าน|สร้างกระท่อม|สร้างที่พัก|ทำบ้าน|build|shelter|house|hut)/i,
        breed_animals: /(?:ผสมพันธุ์|ขยายพันธุ์|breed)/i,
        enchant: /(?:เอนชานต์|enchant)/i,
        brew: /(?:ปรุงยา|brew|potion)/i,
        trade: /(?:เทรด|แลกของ|ชาวบ้าน|trade|villager)/i,
        deliver_items: /(?:เอามาให้|ส่งของ|ขอ|โยน|ทิ้ง|deliver|give|drop)/i
    };
    let lastChatActionOutcome = { action: '', at: 0 };

    function pushMemory(entry) {
        recentMemory.push({
            at: new Date().toISOString().slice(11, 19),
            ...entry
        });
        if (recentMemory.length > 5) recentMemory.shift();
    }

    function pushChatHistory(role, content) {
        const clean = String(content || '').trim().slice(0, 90);
        if (!clean) return;
        chatHistory.push({ role, content: clean });
        while (chatHistory.length > 4) chatHistory.shift();
    }

    function normalizeDeliverFilter(raw) {
        const s = String(raw || '').toLowerCase().trim();
        if (!s || s === 'all' || s.includes('ทั้งหมด')) return 'all';
        if (s.includes('wood') || s.includes('log') || s.includes('ไม้')) return 'wood';
        if (s.includes('stone') || s.includes('cobble') || s.includes('หิน')) return 'stone';
        if (s.includes('ore') || s.includes('iron') || s.includes('coal') || s.includes('แร่') || s.includes('เหล็ก')) return 'ore';
        if (s.includes('food') || s.includes('beef') || s.includes('bread') || s.includes('อาหาร') || s.includes('ข้าว')) return 'food';
        if (s.includes('bed') || s.includes('เตียง')) return 'bed';
        if (s.includes('cactus') || s.includes('กระบองเพชร')) return 'cactus';
        return 'all';
    }

    function naturalizeThaiReply(text) {
        let s = String(text || '').trim();
        if (!s) return '';

        // Strip accidental CJK token leaks from multilingual small LLMs
        s = s.replace(/[\u4E00-\u9FFF\u3400-\u4DBF\u3040-\u30FF]+/g, '');

        // Enforce J.A.R.V.I.S. male self-reference ("ผม") and Boss address ("เจ้านาย") if 1.5B slips
        s = s.replace(/นะคะ/g, 'นะครับ').replace(/ค่ะ/g, 'ครับ').replace(/คะ(?=$|[\s?!.,])/g, '');
        s = s.replace(/พระองค์/g, 'เจ้านาย');
        s = s.replace(/ของบอส/g, 'ของเจ้านาย');
        s = s.replace(/(?<![ก-๙A-Za-z0-9])บอส(?=(?:เสียชีวิต|ตาย|อยู่|บอก|ต้องการ|กำลัง|อาจ|จะ|ได้|พลาด|ร้องขอ))/g, 'เจ้านาย');
        s = s.replace(/(?<![ก-๙])(?:ดิฉัน|ฉัน)(?!ท)/g, 'ผม');
        s = s.replace(/(?<!ขอบ)คุณ(?!(?:ภาพ|ค่า|สมบัติ|ธรรม|ประโยชน์|หมอ|ครู|นาย|หญิง|ปู่|ย่า|ตา|ยาย|พ่อ|แม่))/g, 'เจ้านาย');
        s = s.replace(/เจ้านาย\s*เจ้านาย/g, 'เจ้านาย');

        // Soften stiff double-titles like "ท่านเจ้านาย" -> "เจ้านาย"
        s = s.replace(/ท่านเจ้านาย/g, 'เจ้านาย');

        // Remove redundant leading "ครับท่าน / ครับ" when the sentence already has text after it
        s = s.replace(/^(?:ครับผม|ครับท่าน|ครับ)[,\s]+(?=[ก-๙A-Za-z0-9])/u, '');

        // Remove "ครับ/นะครับ" right before Thai conjunctions
        s = s.replace(/([ก-๙]+)(?:ครับท่าน|ครับผม|นะครับ|ครับ)\s+(และ|หรือ|แต่|โดย|ซึ่ง|จากนั้น|เดี๋ยว|ตอนนี้|งั้น)/g, '$1 $2');

        // If multiple "ครับ" particles appear across sub-clauses, keep only the final one
        let guard = 0;
        while (guard < 3) {
            const next = s.replace(/([ก-๙]+)(?:ครับท่าน|ครับผม|นะครับ|ครับ)\s+([ก-๙]{2,}.*?(?:ครับท่าน|ครับผม|นะครับ|ครับ))/g, '$1 $2');
            if (next === s) break;
            s = next;
            guard++;
        }

        return s.replace(/\s+/g, ' ').trim();
    }

    function setCooldown(actionName, durationMs) {
        actionCooldowns.set(actionName, Date.now() + durationMs);
    }

    function isOnCooldown(actionName) {
        const until = actionCooldowns.get(actionName);
        if (!until) return false;
        if (Date.now() >= until) {
            actionCooldowns.delete(actionName);
            return false;
        }
        return true;
    }

    function collectPerception() {
        const pos = bot.entity ? bot.entity.position : null;
        const boss = getBoss ? getBoss() : null;
        const flags = getStateFlags ? getStateFlags() : {};
        const items = bot.inventory ? bot.inventory.items() : [];

        let bossDist = 'out_of_sight';
        if (pos && boss && boss.entity && boss.entity.position) {
            bossDist = Math.round(pos.distanceTo(boss.entity.position));
        }

        const hostiles = [];
        if (pos && bot.entities) {
            for (const entity of Object.values(bot.entities)) {
                if (!entity || !entity.position || !entity.name) continue;
                const lower = entity.name.toLowerCase();
                if (HOSTILE_KEYWORDS.some(k => lower.includes(k))) {
                    const dist = pos.distanceTo(entity.position);
                    if (dist <= 16) {
                        hostiles.push({ name: entity.name, dist: Math.round(dist) });
                    }
                }
            }
            hostiles.sort((a, b) => a.dist - b.dist);
        }

        let foodCount = 0;
        let woodCount = 0;
        let stoneCount = 0;
        let torchCount = 0;
        let hasSword = false;
        let hasAxe = false;
        let hasPickaxe = false;
        let hasArmorInBag = false;

        const itemTotals = {};
        for (const item of items) {
            const rawName = (item.name || '').toLowerCase();
            const n = rawName;
            if (rawName) itemTotals[rawName] = (itemTotals[rawName] || 0) + item.count;
            if (FOOD_KEYWORDS.some(k => n.includes(k))) foodCount += item.count;
            if (n.includes('log') || n.includes('planks')) woodCount += item.count;
            if (n.includes('cobblestone') || n === 'stone') stoneCount += item.count;
            if (n.includes('torch')) torchCount += item.count;
            if (n.includes('sword')) hasSword = true;
            if (n.includes('_axe')) hasAxe = true;
            if (n.includes('pickaxe')) hasPickaxe = true;
            if (n.includes('helmet') || n.includes('chestplate') || n.includes('leggings') || n.includes('boots')) {
                hasArmorInBag = true;
            }
        }

        const allItemsSummary = Object.entries(itemTotals)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 24)
            .reduce((acc, [k, v]) => { acc[k] = v; return acc; }, {});

        let nearbyBed = false;
        let nearbyWood = false;
        let nearbyStations = [];
        let nearbyHazards = [];
        let biomeName = null;
        const safeProbe = (fn, fallback = null) => { try { return fn(); } catch (e) { return fallback; } };

        nearbyBed = safeProbe(() => !!bot.findBlock({
            matching: b => typeof bot.isABed === 'function' ? bot.isABed(b) : !!(b && b.name && b.name.includes('_bed')),
            maxDistance: 16
        }), false);

        nearbyWood = safeProbe(() => !!bot.findBlock({
            matching: b => b && b.name && b.name.includes('_log'),
            maxDistance: 16
        }), false);

        nearbyStations = safeProbe(() => {
            const stationNames = new Set([
                'chest', 'trapped_chest', 'crafting_table', 'furnace', 'blast_furnace',
                'smoker', 'enchanting_table', 'brewing_stand', 'nether_portal', 'farmland', 'anvil'
            ]);
            const stationFound = new Set();
            const foundPos = bot.findBlocks({
                matching: b => b && stationNames.has(b.name),
                maxDistance: 16,
                count: 24
            }) || [];
            for (const fp of foundPos) {
                const blk = typeof bot.blockAt === 'function' ? bot.blockAt(fp) : null;
                if (blk && blk.name) stationFound.add(blk.name);
            }
            return Array.from(stationFound);
        }, []);

        if (safeProbe(() => !!bot.findBlock({
            matching: b => b && b.name && b.name.includes('lava'),
            maxDistance: 12
        }), false)) {
            nearbyHazards.push('lava_nearby');
        }

        safeProbe(() => {
            if (pos && typeof bot.blockAt === 'function') {
                const standingBlk = bot.blockAt(pos);
                biomeName = standingBlk?.biome?.name || null;
                // Check steep drop (>=4 air blocks down within 2 blocks around bot)
                for (const [dx, dz] of [[2, 0], [-2, 0], [0, 2], [0, -2]]) {
                    let airDepth = 0;
                    for (let dy = -1; dy >= -4; dy--) {
                        const probe = bot.blockAt(pos.offset(dx, dy, dz));
                        if (probe && (probe.name === 'air' || probe.name === 'cave_air')) airDepth++;
                        else break;
                    }
                    if (airDepth >= 4) {
                        nearbyHazards.push('steep_cliff_nearby');
                        break;
                    }
                }
            }
        });

        const passiveCounts = {};
        if (pos && bot.entities) {
            const passiveKeys = ['cow', 'sheep', 'pig', 'chicken', 'villager', 'horse', 'wolf'];
            for (const entity of Object.values(bot.entities)) {
                if (!entity || !entity.position || !entity.name) continue;
                const lower = entity.name.toLowerCase();
                if (passiveKeys.includes(lower) && pos.distanceTo(entity.position) <= 20) {
                    passiveCounts[lower] = (passiveCounts[lower] || 0) + 1;
                }
            }
        }

        let bossStatus = null;
        if (boss && boss.entity) {
            const eq = Array.isArray(boss.entity.equipment) ? boss.entity.equipment : [];
            const armorNames = eq.slice(2, 6).filter(Boolean).map(i => i.name).filter(Boolean);
            bossStatus = {
                held_item: boss.entity.heldItem?.name || eq[0]?.name || null,
                armor_pieces: armorNames.length,
                armor: armorNames
            };
        }

        const home = getHomeLocation ? getHomeLocation() : null;

        return {
            hp: Math.round(bot.health ?? 20),
            food: Math.round(bot.food ?? 20),
            time: getTimePhase(bot.time?.timeOfDay),
            time_info: getTimeAndDayInfo(),
            pos: pos ? { x: Math.round(pos.x), y: Math.round(pos.y), z: Math.round(pos.z) } : null,
            home_saved: !!home,
            boss_dist: bossDist,
            boss_status: bossStatus,
            nearby_hostiles: hostiles.slice(0, 4),
            nearby_bed: nearbyBed,
            nearby_wood: nearbyWood,
            radar: {
                biome: biomeName,
                y: pos ? Math.round(pos.y) : null,
                stations: nearbyStations,
                hazards: nearbyHazards,
                passive_mobs: passiveCounts
            },
            inventory: {
                food: foodCount,
                wood: woodCount,
                stone: stoneCount,
                torches: torchCount,
                held_item: bot.heldItem?.name || null,
                has_sword: hasSword,
                has_axe: hasAxe,
                has_pickaxe: hasPickaxe,
                armor_in_bag: hasArmorInBag,
                used_slots: items.length,
                all_items: allItemsSummary
            },
            state: {
                guarding: !!flags.isGuarding,
                working: !!flags.isWorking,
                sleeping: !!bot.isSleeping
            },
            cooldowns: Array.from(actionCooldowns.keys()),
            recent_memory: recentMemory.slice(-3)
        };
    }

    function parseJsonSafe(raw) {
        const text = String(raw || '').trim();
        if (!text) return {};
        try {
            return JSON.parse(text);
        } catch (e) {
            const cleaned = text.replace(/```(?:json)?/gi, '').replace(/```/g, '').trim();
            const m = cleaned.match(/\{[\s\S]*\}/);
            if (m) {
                try { return JSON.parse(m[0]); } catch (e2) {}
            }
            return {};
        }
    }

    async function callGroq(messages, temperature = 0.35) {
        let lastErr = null;
        for (const modelName of GROQ_MODELS) {
            for (const useJsonFormat of [true, false]) {
                const controller = new AbortController();
                const timer = setTimeout(() => controller.abort(), GROQ_TIMEOUT_MS);
                try {
                    const payload = {
                        model: modelName,
                        messages,
                        temperature,
                        max_tokens: 350,
                        reasoning_effort: modelName.includes('qwen') ? 'none' : 'low'
                    };
                    if (useJsonFormat) {
                        payload.response_format = { type: 'json_object' };
                    }
                    const response = await fetch('https://api.groq.com/openai/v1/chat/completions', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Authorization': `Bearer ${GROQ_API_KEY}`
                        },
                        signal: controller.signal,
                        body: JSON.stringify(payload)
                    });
                    if (!response.ok) {
                        const errBody = await response.text().catch(() => '');
                        if (response.status === 400 && useJsonFormat && /response_format|json_object|reasoning_effort/i.test(errBody)) {
                            continue;
                        }
                        throw new Error(`Groq HTTP ${response.status} (${modelName})`);
                    }
                    const data = await response.json();
                    const raw = data?.choices?.[0]?.message?.content || '';
                    const parsed = parseJsonSafe(raw);
                    if (parsed && typeof parsed === 'object' && Object.keys(parsed).length > 0) {
                        activeBackend = 'groq';
                        activeModel = modelName;
                        ollamaOnline = true;
                        return parsed;
                    }
                    throw new Error(`Groq empty/invalid JSON (${modelName})`);
                } catch (err) {
                    lastErr = err;
                    if (!useJsonFormat) break;
                    if (err && /Groq HTTP (?:404|400|429)/.test(err.message)) break;
                } finally {
                    clearTimeout(timer);
                }
            }
        }
        throw lastErr || new Error('Groq unavailable');
    }

    async function callOllamaLocal(messages, temperature = 0.15) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), OLLAMA_TIMEOUT_MS);

        try {
            const response = await fetch(`${OLLAMA_URL}/api/chat`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                signal: controller.signal,
                body: JSON.stringify({
                    model: OLLAMA_MODEL,
                    messages,
                    stream: false,
                    format: 'json',
                    keep_alive: '15m',
                    options: {
                        temperature,
                        num_ctx: 1024,
                        num_predict: 80,
                        num_gpu: OLLAMA_NUM_GPU
                    }
                })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const data = await response.json();
            activeBackend = 'ollama';
            activeModel = OLLAMA_MODEL;
            ollamaOnline = true;
            const raw = data?.message?.content || '{}';
            return parseJsonSafe(raw);
        } finally {
            clearTimeout(timer);
        }
    }

    async function callOllama(messages, temperature = 0.15) {
        if (GROQ_API_KEY) {
            try {
                return await callGroq(messages, temperature);
            } catch (groqErr) {
                console.warn(`[BRAIN] Groq fallback -> local Ollama (${groqErr.message})`);
            }
        }
        return await callOllamaLocal(messages, temperature);
    }

    async function executeBrainAction(actionName, params = {}) {
        const act = (actionName || 'idle').toLowerCase().trim();
        switch (act) {
            case 'idle':
            case 'none':
                return 'Stayed idle';
            case 'follow_boss':
                return actions.follow();
            case 'stop':
                return actions.stop();
            case 'guard':
                return actions.guard();
            case 'eat':
                return await actions.eat();
            case 'sleep':
                return await actions.sleep();
            case 'wake':
                return await actions.wake();
            case 'chop_wood':
                return await actions.chopWood(params.text || 'ตัดไม้ 3 อัน');
            case 'mine_stone':
                return await actions.mineBlocks('stone', params.text || 'ขุดหิน 5 อัน');
            case 'mine':
            case 'mine_ore': {
                const { detectOreRequest } = require('./advanced_skills');
                const rawMsg = String(params.rawMessage || params.text || '');
                const explicitOre = detectOreRequest(rawMsg);
                const oreCount = params.count && params.count > 1
                    ? ` ${params.count}`
                    : (/\d+/.test(rawMsg) ? ` ${rawMsg.match(/\d+/)[0]}` : '');
                if (!explicitOre) {
                    return await actions.mineBlocks('ore', `หาแร่${oreCount || ' 4'}`);
                }
                return await actions.mineBlocks('ore', `${explicitOre.key}${oreCount}`);
            }
            case 'equip_armor':
                return await actions.equipArmor();
            case 'equip_weapon':
            case 'equip_sword':
                return actions.equipWeapon ? await actions.equipWeapon(params.target || params.text || '') : 'Unavailable';
            case 'place_torch':
                return await actions.placeTorch();
            case 'deposit_chest':
                return await actions.depositChest('all', false);
            case 'withdraw_chest':
                return await actions.withdrawChest(params.target || params.text || '', params.count || 64);
            case 'craft':
                return await actions.craft(params.target || params.text || '', params.text || '');
            case 'smelt':
                return await actions.smelt(params.target || params.text || '');
            case 'deliver_items':
                return await actions.deliverItems(normalizeDeliverFilter(params.target || params.text));
            case 'set_home':
                return actions.setHome(params.text || '');
            case 'teleport_home':
                return actions.teleportHome();
            case 'tp_boss':
                return actions.tpBoss();
            case 'farm':
                return actions.farm ? await actions.farm() : 'Farm skill unavailable';
            case 'hunt':
            case 'hunt_food':
                return actions.huntFood ? await actions.huntFood(params.target || params.text || '') : 'Hunt skill unavailable';
            case 'breed_animals':
                return actions.breedAnimals ? await actions.breedAnimals() : 'Breed skill unavailable';
            case 'build_shelter':
                return actions.buildShelter ? await actions.buildShelter(params.text || '') : 'Build shelter skill unavailable';
            case 'enchant':
                return actions.enchant ? await actions.enchant(params.target || params.text || '') : 'Enchant skill unavailable';
            case 'brew':
                return actions.brew ? await actions.brew(params.target || params.text || '') : 'Brew skill unavailable';
            case 'trade':
                return actions.trade ? await actions.trade(params.target || params.text || '') : 'Trade skill unavailable';
            case 'status':
                return actions.statusReport();
            case 'inventory':
                return actions.inventoryCheck();
            case 'chat':
                return 'Replied in chat';
            default:
                return `Ignored unknown brain action: ${act}`;
        }
    }

    async function thinkAndAct(trigger = 'heartbeat') {
        if (!autonomyEnabled || isThinking || !bot.entity) return null;

        const flags = getStateFlags ? getStateFlags() : {};
        if (flags.isWorking || flags.isGuarding || bot.isSleeping || bot.pvp?.target) {
            return null;
        }

        isThinking = true;
        try {
            const state = collectPerception();

            // 1. Deterministic Survival & Bodyguard Reflexes (0ms, zero hallucination risk)
            let chosen = null;
            let thought = '';
            let say = '';

            if (state.nearby_hostiles.length > 0) {
                chosen = 'guard';
                thought = `Reflex: hostile ${state.nearby_hostiles[0].name} at ${state.nearby_hostiles[0].dist}m`;
                say = `ตรวจพบ ${state.nearby_hostiles[0].name} เข้าใกล้! เข้าสู่โหมดคุ้มกันครับท่าน`;
            } else if (state.food < 14 && state.inventory.food > 0 && !isOnCooldown('eat')) {
                chosen = 'eat';
                thought = `Reflex: food ${state.food}/20 low`;
            } else if (state.inventory.armor_in_bag && !isOnCooldown('equip_armor')) {
                chosen = 'equip_armor';
                thought = 'Reflex: unequipped armor in bag';
            } else if (typeof state.boss_dist === 'number' && state.boss_dist > 14) {
                chosen = 'follow_boss';
                thought = `Reflex: boss distance ${state.boss_dist}m`;
            }

            // 2. LLM Tactical Reasoning (qwen2.5:1.5b) when immediate survival is stable
            if (!chosen) {
                const systemPrompt = [
                    'You are JARVIS_Suit tactical AI in Minecraft.',
                    'Choose 1 action from: idle, sleep, chop_wood, place_torch, deposit_chest.',
                    'Guidance: sleep if night/sunset and bed=true; chop_wood if wood<6 and nearWood=true; deposit_chest if slots>=28; otherwise idle.',
                    'Never choose an action listed in cooldowns.',
                    'Return JSON: {"reason":"why","action":"<choice>","say":"short Thai note or empty"}'
                ].join('\n');

                const compactState = {
                    time: state.time,
                    bed: state.nearby_bed,
                    nearWood: state.nearby_wood,
                    wood: state.inventory.wood,
                    torches: state.inventory.torches,
                    slots: state.inventory.used_slots,
                    cooldowns: state.cooldowns
                };
                const userPrompt = `${trigger} | ${JSON.stringify(compactState)}`;
                const decision = await callOllama([
                    { role: 'system', content: systemPrompt },
                    { role: 'user', content: userPrompt }
                ], 0.1);

                totalThoughts += 1;
                chosen = (decision?.action || 'idle').toLowerCase().trim();
                thought = String(decision?.reason || decision?.thought || '').slice(0, 120);
                say = naturalizeThaiReply(decision?.say || '');

                // Guard against illogical 1.5B choices
                if (chosen === 'sleep' && (state.time === 'day' || !state.nearby_bed)) {
                    chosen = 'idle';
                } else if (chosen === 'eat' && state.food >= 14) {
                    chosen = 'idle';
                }
            } else {
                totalThoughts += 1;
            }

            lastThought = {
                at: new Date().toISOString(),
                trigger,
                action: chosen,
                thought,
                say
            };

            console.log(`[BRAIN] (${trigger}) -> ${chosen} | ${thought}`);

            if (chosen !== 'idle' && isOnCooldown(chosen)) {
                console.log(`[BRAIN] Action '${chosen}' skipped due to cooldown.`);
                return lastThought;
            }

            if (chosen === 'idle') {
                await maybeProactiveTalk(state);
                return lastThought;
            }

            if (say && (Date.now() - lastAutonomousChatAt >= CHAT_COOLDOWN_MS)) {
                speakProactively(say);
                lastAutonomousChatAt = Date.now();
            }

            const result = await executeBrainAction(chosen);
            const resText = String(result || '');
            pushMemory({ trigger, action: chosen, result: resText.slice(0, 80) });

            // Backoff on failures or non-repeatable actions so we never spam loops
            if (resText.includes('No bed') || resText.includes('Sleep handled') || resText.includes('not dark')) {
                setCooldown('sleep', 90000);
            } else if (resText.includes('ไม่พบต้นไม้') || resText.includes('No wood')) {
                setCooldown('chop_wood', 60000);
            } else if (resText.includes('ไม่พบกล่อง') || resText.includes('No chest')) {
                setCooldown('deposit_chest', 90000);
            } else if (chosen === 'equip_armor') {
                setCooldown('equip_armor', 60000);
            } else if (chosen === 'chop_wood') {
                setCooldown('chop_wood', 45000);
            }

            return lastThought;
        } catch (err) {
            ollamaOnline = false;
            console.warn(`[BRAIN] Autonomous think skipped (${err.name === 'AbortError' ? 'timeout' : err.message})`);
            return null;
        } finally {
            isThinking = false;
        }
    }

    function speakProactively(rawText) {
        const clean = naturalizeThaiReply(rawText).slice(0, 220);
        if (!clean) return '';
        bot.chat(clean);
        pushChatHistory('assistant', clean);
        if (typeof onProactiveSpeak === 'function') {
            try { onProactiveSpeak(clean); } catch (e) {}
        }
        return clean;
    }

    async function maybeProactiveTalk(state, forceTopic = '', detailText = '') {
        if (!proactiveChatEnabled || bot.isSleeping) return null;

        const now = Date.now();
        const prevPhase = lastTimePhase;
        lastTimePhase = state.time;
        const timeInfo = state.time_info || getTimeAndDayInfo();
        const prevMcDay = lastObservedMcDay;
        if (timeInfo.mc_day_raw !== null) {
            lastObservedMcDay = timeInfo.mc_day_raw;
        }

        if (!forceTopic) {
            if (now - lastProactiveTalkAt < PROACTIVE_CHAT_COOLDOWN_MS) return null;
            if (lastBossChatAt && (now - lastBossChatAt < BOSS_SILENCE_BEFORE_TALK_MS)) return null;
        }

        let topic = forceTopic;
        if (!topic) {
            if (prevMcDay !== null && timeInfo.mc_day_raw !== null && timeInfo.mc_day_raw > prevMcDay) {
                topic = 'morning';
            } else if (prevPhase === 'day' && (state.time === 'sunset' || state.time === 'night')) {
                topic = 'nightfall';
            } else if ((prevPhase === 'night' || prevPhase === 'sunrise') && state.time === 'day') {
                topic = 'morning';
            } else if (state.hp < 14) {
                topic = 'low_hp';
            } else {
                topic = 'idle_companion';
            }
        }

        const topicHint = detailText || {
            nightfall: 'พระอาทิตย์กำลังจะตก ฟ้าเริ่มมืดแล้ว',
            morning: 'เช้าวันใหม่แล้ว',
            low_hp: 'พลังชีวิตของเราเหลือน้อย บาดเจ็บอยู่',
            found_diamond: 'เพิ่งเก็บเพชรได้ในเกม เป็นเรื่องน่ายินดี',
            found_rare_ore: 'เพิ่งเก็บแร่หายากหรือทองได้ในเกม',
            bot_respawned: 'ระบบเพิ่งฟื้นคืนชีพกลับมาหลังพลาดท่า',
            morning_wake: 'เพิ่งตื่นนอนรับเช้าวันใหม่ในเกม',
            boss_hurt: 'เจ้านายเพิ่งถูกโจมตีหรือได้รับบาดเจ็บในเกม!',
            boss_advancement: 'เจ้านายเพิ่งปลดล็อกความสำเร็จ (Advancement) ใหม่ในเกม!',
            boss_died: 'เจ้านายเพิ่งพลาดท่าเสียชีวิตในเกม ให้ปลอบใจหรือเสนอความช่วยเหลือ',
            idle_companion: 'อยู่ด้วยกันมาสักพักแล้ว อยากชวนคุยหรือชวนทำกิจกรรมในเกม'
        }[topic] || topic;

        const recentAssistantLines = chatHistory
            .filter(m => m.role === 'assistant')
            .slice(-3)
            .map(m => m.content);

        const systemPrompt = [
            JARVIS_PERSONA_RULES,
            'ภารกิจ: คิดคำพูดภาษาไทย 1-2 ประโยคสั้นๆ เองทั้งหมด เพื่อทักทายหรือชวนเจ้านายคุยก่อนอย่างเป็นธรรมชาติ ตามสถานการณ์และสภาพแวดล้อมในเกมตอนนี้',
            'ข้อกำหนด:',
            '- พูดคุยเหมือนเพื่อนคู่หูเล่นเกมด้วยกันหรือผู้ช่วย J.A.R.V.I.S. ที่ช่างสังเกต (ทักทาย ชวนคุยเรื่องเวลา ทรัพยากร สุขภาพ มอนสเตอร์ หรือชวนลุยต่อ)',
            '- ห้ามพูดซ้ำกับข้อความใน avoid_saying เด็ดขาด และห้ามแปลสำนวนภาษาอังกฤษตรงตัว (ให้ใช้ภาษาไทยที่คนจริงๆ พูดกัน)',
            '- ตอบเป็น JSON เท่านั้น: {"say":"<คำพูดภาษาไทยที่เป็นธรรมชาติ 1-2 ประโยค>"}'
        ].join('\n');

        const userPrompt = `Situation: ${topic} (${topicHint}) | avoid_saying=${JSON.stringify(recentAssistantLines)} | GameState=${JSON.stringify({
            time: state.time,
            clock: timeInfo,
            my_status: {
                jarvis_hp: state.hp,
                jarvis_food: state.food,
                held_item: state.inventory?.held_item || null,
                inventory_items: state.inventory?.all_items || state.inventory
            },
            player_status: {
                distance: state.boss_dist,
                ...(state.boss_status || {})
            },
            environment_radar: {
                ...(state.radar || {}),
                nearby_monsters: state.nearby_hostiles.length
            },
            remembered_facts: persistentMemory.facts,
            recent: state.recent_memory
        })}`;

        const promptMessages = [
            { role: 'system', content: systemPrompt },
            { role: 'user', content: userPrompt }
        ];

        const isInvalidOrRepeat = (text) => {
            if (!text || !/[\u0E00-\u0E7F]/.test(text) || /[\u4E00-\u9FFF]/.test(text)) return true;
            if (/(?:ฉัน|ดิฉัน)/.test(text) || /(?<!ขอบ)คุณ(?!(?:ภาพ|ค่า|สมบัติ|ธรรม|ประโยชน์|หมอ|ครู|นาย|หญิง|ปู่|ย่า|ตา|ยาย|พ่อ|แม่))/.test(text)) return true;
            const norm = text.replace(/\s+/g, '');
            return recentAssistantLines.some(prev => prev && norm === prev.replace(/\s+/g, ''));
        };

        let decision = await callOllama(promptMessages, GROQ_API_KEY ? 0.7 : 0.35);
        let rawSay = typeof decision?.say === 'string' ? decision.say.trim() : '';
        if (isInvalidOrRepeat(rawSay)) {
            decision = await callOllama([
                ...promptMessages,
                { role: 'user', content: 'กรุณาตอบใหม่เป็นภาษาไทยที่เป็นธรรมชาติ แทนตัวเองว่า ผม เรียกผู้เล่นว่า เจ้านาย/ท่าน และห้ามซ้ำ avoid_saying ใน JSON {"say":"..."}' }
            ], GROQ_API_KEY ? 0.55 : 0.3);
            rawSay = typeof decision?.say === 'string' ? decision.say.trim() : '';
        }

        const spoken = (/[\u0E00-\u0E7F]/.test(rawSay) && !recentAssistantLines.includes(naturalizeThaiReply(rawSay)))
            ? speakProactively(rawSay)
            : (/[\u0E00-\u0E7F]/.test(rawSay) ? speakProactively(rawSay) : '');
        if (spoken) {
            lastProactiveTalkAt = Date.now();
            lastAutonomousChatAt = lastProactiveTalkAt;
            lastThought = {
                at: new Date().toISOString(),
                trigger: `proactive:${topic}`,
                action: 'proactive_chat',
                thought: topic,
                say: spoken
            };
            console.log(`[BRAIN PROACTIVE] (${topic}) -> "${spoken}"`);
        }
        return spoken || null;
    }

    async function handleNaturalChat(username, message) {
        if (!bot.entity) return 'Bot not spawned yet';
        lastBossChatAt = Date.now();

        // Wait briefly if autonomous think is currently holding the 2GB VRAM lock
        let waitTries = 0;
        while (isThinking && waitTries < 15) {
            await new Promise(r => setTimeout(r, 300));
            waitTries++;
        }

        isThinking = true;
        try {
            const state = collectPerception();
            const systemPrompt = [
                JARVIS_PERSONA_RULES,
                'หลักการตอบสนทนา:',
                '- ค่าเริ่มต้นคือ action="chat" สำหรับการชวนคุย ทักทาย ถามไถ่ เล่าเรื่อง หรือพูดคุยทั่วไป ให้คิดคำตอบภาษาไทยเองอย่างเป็นธรรมชาติ ฉลาด และไม่ซ้ำซาก (ห้ามแปลตรงตัวจากภาษาอังกฤษ)',
                '- ห้ามเลือก action="status" เพียงเพราะเจ้านายถามว่าเหนื่อยมั้ย เป็นไงบ้าง กี่โมงแล้ว วันนี้วันที่เท่าไหร่ เล่นมานานแค่ไหน หรือเล่นมาแล้วกี่วันในเกม (คำถามเรื่องเวลา/วัน/ความรู้สึกให้ใช้ action="chat" และตอบจากข้อมูล clock เสมอ; ใช้ "status" เฉพาะเมื่อเจ้านายสั่งเช็คสถานะระบบ/HP โดยตรง)',
                '- ความเข้าใจบริบท: แยก "my_status" (HP/กระเป๋า/ของในมือของตัวผมเอง) ออกจาก "player_status" (ของในมือ/เกราะของเจ้านาย) เสมอ; และตรวจ "environment_radar.hazards" (เช่น lava_nearby, steep_cliff_nearby) ทุกครั้งเมื่อพูดถึงความปลอดภัยรอบตัว',
                '- เลือก action คำสั่งในเกมเฉพาะเมื่อเจ้านายสั่งให้ทำชัดเจนเท่านั้น จากรายการนี้:',
                '  follow_boss, stop, guard, eat, sleep, wake, chop_wood, mine_stone, mine_ore, craft, smelt, deliver_items, withdraw_chest, deposit_chest, equip_armor, equip_weapon, place_torch, set_home, teleport_home, tp_boss, farm, hunt_food, breed_animals, build_shelter, enchant, brew, trade, status, inventory',
                '- คำแนะนำ action: ทำฟาร์ม/เก็บเกี่ยว/ปลูกผักใช้ farm; ล่าสัตว์หาเนื้อ/อาหารจากวัว-หมู-ไก่-แกะใช้ hunt_food; ผสมพันธุ์สัตว์ใช้ breed_animals; สร้างบ้าน/ที่พักฉุกเฉินใช้ build_shelter; เอนชานต์อาวุธ/เกราะใช้ enchant; ปรุงยาใช้ brew; เทรดกับชาวบ้าน/Villager ใช้ trade; สร้าง/คราฟของใช้ craft (target ภาษาอังกฤษ); เผาของใช้ smelt; เอาของมาให้ใช้ deliver_items; สลับถือดาบ/อาวุธ/เครื่องมือในมือใช้ equip_weapon (ห้ามตอบปากเปล่าว่าสลับเป็นดาบหรือถืออาวุธแล้วด้วย chat โดยไม่เรียก equip_weapon); ถ้าเลือก action คำสั่งในเกมให้ตั้ง reply="" เว้นแต่ต้องพูดสั้นๆ',
                '- ข้อบังคับกันหลอนซ้ำคำสั่ง (CRITICAL): ห้ามเรียก action งานเดิมซ้ำจาก recent_memory เด็ดขาด หากข้อความล่าสุดของเจ้านายเป็นแค่การเรียกชื่อ ทักทาย รับทราบ หรือพูดคุย ("จาร์วิส", "ok", "โอเค", "รู้แล้ว", "เข้าใจแล้ว", "ไม่เป็นไร") ต้องเลือก action="chat" เสมอ; และหากเจ้านายถามวิธีทำหรือถามความรู้ ("คราฟยังไง", "ทำยังไง", "คืออะไร", "รู้จักไหม") ให้ตอบอธิบายด้วย action="chat" ห้ามเรียก action คำสั่ง',
                '- คำสั่งขุดแร่ (mine_ore): หากเจ้านายสั่งขุด/หาแร่โดยยังไม่ระบุชนิดแร่ (เช่น "ไปขุดแร่มา 20 อัน") ห้ามเดาชนิดแร่เอง ให้เลือก action="mine_ore", ตั้ง target="", ใส่ count ตามจำนวนที่สั่ง และตั้ง reply="" เพื่อให้ระบบถามเจ้านายว่าต้องการแร่อะไร; แต่ถ้าระบุชนิดแร่มาแล้วให้ใส่ target เป็นชื่อแร่ภาษาอังกฤษ (coal, iron, copper, gold, diamond, redstone, lapis, emerald)',
                '- ความจำระยะยาว: ถ้าเจ้านายบอกเรื่องส่วนตัวหรือสั่งให้จำข้อมูลสำคัญ (เช่น ชอบอะไร บ้านอยู่ไหน แผนที่จะทำ) ให้สรุปสั้นๆ ใส่ใน "remember" มิฉะนั้นใส่ ""',
                'ตอบเป็น JSON เท่านั้น: {"action":"<action_name>","target":"<english_item_or_empty>","count":1,"remember":"<ข้อเท็จจริงสำคัญที่ควรจำหรือว่าง>","reply":"<คำพูดภาษาไทยที่คิดเองอย่างเป็นธรรมชาติ>"}'
            ].join('\n');

            const userPrompt = `<${username}>: "${message}" | gameContext:${JSON.stringify({
                time: state.time,
                clock: state.time_info,
                my_status: {
                    jarvis_hp: state.hp,
                    jarvis_food: state.food,
                    held_item: state.inventory.held_item,
                    inventory_items: state.inventory.all_items
                },
                player_status: {
                    distance: state.boss_dist,
                    ...(state.boss_status || {})
                },
                environment_radar: {
                    ...(state.radar || {}),
                    nearby_monsters: state.nearby_hostiles.length
                },
                remembered_facts: persistentMemory.facts,
                recent: state.recent_memory
            })}`;

            const messages = [
                { role: 'system', content: systemPrompt },
                ...chatHistory,
                { role: 'user', content: userPrompt }
            ];

            const decision = await callOllama(messages, GROQ_API_KEY ? 0.45 : 0.2);

            totalThoughts += 1;
            let chosen = (decision?.action || 'chat').toLowerCase().trim();
            if (chosen.includes('|')) {
                chosen = chosen.split('|')[0].trim() || 'chat';
            }
            const target = String(decision?.target || '').trim();
            let reply = naturalizeThaiReply(decision?.reply || '');
            const count = Math.min(Math.max(parseInt(decision?.count || '1', 10) || 1, 1), 64);
            if (decision?.remember) {
                rememberFact(decision.remember);
            }

            // Deterministic anti-loop guard: short greetings / acknowledgements / gratitude / name calls must NEVER trigger world actions again
            const isPureAckOrCall = /^(?:จาร์วิส|jarvis|ครับ|ครับผม|โอเค|โอเคครับ|ok|okay|รู้แล้ว|โอเครู้แล้ว|เข้าใจแล้ว|เข้าใจแล้วครับ|ไม่เป็นไร|อ๋อ|ได้ครับ|ได้ๆ|อืม|เฮ้|ฮัลโหล|ขอบคุณ|ขอบคุณครับ|ขอบคุณมาก|โอเคขอบคุณมาก|พอแล้ว|พอแล้วครับ)(?:[\s!.,?]+(?:จาร์วิส|jarvis|ครับ|มาก|ok|okay|รู้แล้ว|ไม่เป็นไร|ขอบคุณ|ขอบคุณมาก))*[\s!.,?]*$/i.test(message.trim());
            if (isPureAckOrCall && chosen !== 'chat' && chosen !== 'idle' && chosen !== 'none' && chosen !== 'stop') {
                chosen = 'chat';
                if (!reply) {
                    reply = /ขอบคุณ/.test(message)
                        ? 'ยินดีรับใช้ครับเจ้านาย มีอะไรให้ช่วยต่อสั่งได้เลยครับ'
                        : (/^(?:จาร์วิส|jarvis|เฮ้|ฮัลโหล)/i.test(message.trim())
                            ? 'ครับเจ้านาย มีอะไรให้ผมช่วยไหมครับ?'
                            : 'รับทราบครับเจ้านาย มีอะไรให้ช่วยต่อสั่งได้เลยครับ');
                }
            }
            const isWhyOrOfftopicQuestion = /(?:ทำไม|ไม่เกี่ยว|โมเดล|run\s*ผ่าน|ได้แค่ก้อนเดียว|อยู่ในตัวไหม|เห็น\s*(?:หมู|วัว|ไก่|แกะ)\s*ไหม)/.test(message);
            if (isWhyOrOfftopicQuestion && chosen !== 'chat' && chosen !== 'idle' && chosen !== 'none' && chosen !== 'stop') {
                chosen = 'chat';
            }
            if (chosen === 'chat' && !/(?:ยังไง|อย่างไร|ไหม|มั้ย|หรอ|เหรอ|หรือเปล่า|คืออะไร|\?)/.test(message) && /(?:ล่า|ไปหา)(?:วัว|หมู|ไก่|แกะ|สัตว์|เนื้อ)/.test(message)) {
                chosen = 'hunt_food';
                reply = '';
            }
            const repeatKeywordRe = ACTION_REPEAT_KEYWORDS[chosen];
            const isRecentRepeat = repeatKeywordRe &&
                lastChatActionOutcome.action === chosen &&
                (Date.now() - lastChatActionOutcome.at) < 45000 &&
                !repeatKeywordRe.test(message) &&
                !/(?:ลองอีก|อีกครั้ง|ซ้ำ|เดินไปหา|หาดู)/.test(message);
            const isUnrequestedHunt = chosen === 'hunt_food' &&
                !ACTION_REPEAT_KEYWORDS.hunt_food.test(message) &&
                !/(?:เดินไปหา|ลองหาดู|ตามหา)/.test(message);
            if (isRecentRepeat || isUnrequestedHunt || (isWhyOrOfftopicQuestion && !reply)) {
                if (isRecentRepeat || isUnrequestedHunt) {
                    console.log(`[BRAIN GUARD] Blocked repeat/unrequested action "${chosen}" for chat: "${message}"`);
                    chosen = 'chat';
                }
                if (!reply || /สัตว์|อาหาร|ไม่พบ|40 บล็อก/.test(reply)) {
                    const chatOnlyDecision = await callOllama([
                        {
                            role: 'system',
                            content: `${JARVIS_PERSONA_RULES}\nตอบสนทนาข้อความล่าสุดของเจ้านายอย่างตรงประเด็น 1-2 ประโยค ห้ามพูดเรื่องงานเดิมที่เพิ่งทำไม่สำเร็จ ตอบเป็น JSON เท่านั้น: {"reply":"<คำตอบภาษาไทย>"}`
                        },
                        { role: 'user', content: `<${username}>: "${message}" | time_period:${state.time}` }
                    ], GROQ_API_KEY ? 0.45 : 0.25);
                    reply = naturalizeThaiReply(chatOnlyDecision?.reply || '');
                }
            }
            if (chosen === 'chat' && !reply) {
                reply = 'ครับเจ้านาย มีอะไรให้ผมช่วยไหมครับ';
            }

            pushChatHistory('user', message);

            lastThought = {
                at: new Date().toISOString(),
                trigger: `chat:${username}`,
                action: chosen,
                thought: target ? `${message.slice(0, 50)} (${target})` : message.slice(0, 80),
                say: reply
            };

            console.log(`[BRAIN CHAT] <${username}> "${message}" -> ${chosen}${target ? `(${target})` : ''} | "${reply}"`);

            const isAction = chosen && chosen !== 'chat' && chosen !== 'idle' && chosen !== 'none';
            if (reply && (!isAction || chosen === 'equip_armor')) {
                bot.chat(reply.slice(0, 220));
            }

            if (isAction) {
                if (chosen === 'stop') {
                    autonomyEnabled = false;
                }
                const paramText = (chosen === 'chop_wood' || chosen === 'mine_stone')
                    ? `${chosen === 'chop_wood' ? 'ตัดไม้' : 'ขุดหิน'} ${Math.min(count, 15)} อัน`
                    : (chosen === 'craft' && count > 1 ? `${target || message} ${count}` : message);
                const result = await executeBrainAction(chosen, { target, count, text: paramText, rawMessage: message });
                lastChatActionOutcome = { action: chosen, at: Date.now() };
                const cleanOutcome = reply || String(result || 'เสร็จเรียบร้อยครับ')
                    .replace(/^No (.+?) nearby$/i, 'ยังไม่พบ$1ใกล้ๆ')
                    .slice(0, 70);
                pushChatHistory('assistant', cleanOutcome);
                pushMemory({ trigger: 'chat', action: chosen, result: String(result || '').slice(0, 80) });
                return result;
            }

            if (reply) {
                pushChatHistory('assistant', reply);
            }
            return reply || 'Replied via brain';
        } catch (err) {
            ollamaOnline = false;
            console.warn(`[BRAIN CHAT] Fallback error: ${err.message}`);
            bot.chat(`รับทราบครับเจ้านาย: ${message} (สมองกล Ollama ขัดข้องชั่วคราวครับ)`);
            return `Brain unavailable: ${err.message}`;
        } finally {
            isThinking = false;
        }
    }

    function triggerUrgent(reason) {
        if (!autonomyEnabled || isThinking) return;
        const now = Date.now();
        if (now - lastUrgentAt < URGENT_COOLDOWN_MS) return;
        lastUrgentAt = now;
        thinkAndAct(`urgent:${reason}`).catch(() => {});
    }

    async function notifyEvent(eventKey, detailText = '') {
        if (!proactiveChatEnabled || isThinking || !bot.entity || bot.isSleeping) return null;
        if (isOnCooldown(`event:${eventKey}`)) return null;
        setCooldown(`event:${eventKey}`, 30000);
        isThinking = true;
        try {
            const state = collectPerception();
            pushMemory({ trigger: 'event', action: eventKey, result: detailText || eventKey });
            savePersistentMemory(true);
            return await maybeProactiveTalk(state, eventKey, detailText);
        } catch (err) {
            return null;
        } finally {
            isThinking = false;
        }
    }

    async function warmup() {
        if (GROQ_API_KEY) {
            console.log(`[BRAIN] Cloud Neural Link armed (${activeModel} via Groq — 0 MB local RAM, offline fallback: ${OLLAMA_MODEL}).`);
            return;
        }
        if (isThinking) return;
        isThinking = true;
        try {
            await callOllama([{ role: 'user', content: 'JSON: {"ok":true}' }]);
            console.log(`[BRAIN] ${OLLAMA_MODEL} warmed up and ready in RAM (CPU mode).`);
        } catch (err) {
            console.warn(`[BRAIN] Warmup skipped (${err.message})`);
        } finally {
            isThinking = false;
        }
    }

    function start() {
        stop();
        sessionStartedAt = Date.now();
        lastFlushedSessionSec = 0;
        sessionStartMcDay = null;
        lastObservedMcDay = null;
        getTimeAndDayInfo();
        lastBossChatAt = Date.now();
        console.log(`[BRAIN] Sub-Cortex online! Backend: ${activeBackend} (${activeModel}) | Interval: ${THINK_INTERVAL_MS / 1000}s`);
        setTimeout(() => { warmup().catch(() => {}); }, 2500);

        heartbeatTimer = setInterval(() => {
            savePersistentMemory(true);
            if (!autonomyEnabled || !bot.entity) return;

            // Quick local threat sensor before waking LLM
            const flags = getStateFlags ? getStateFlags() : {};
            if (!flags.isGuarding && !flags.isWorking && !bot.isSleeping) {
                thinkAndAct('heartbeat').catch(() => {});
            }
        }, THINK_INTERVAL_MS);

        // Fast local reflex sensor every 5s: only wakes LLM early if danger appears!
        reflexTimer = setInterval(() => {
            if (!autonomyEnabled || isThinking || !bot.entity) return;
            const flags = getStateFlags ? getStateFlags() : {};
            if (flags.isGuarding || flags.isWorking || bot.isSleeping) return;

            const pos = bot.entity.position;
            const danger = Object.values(bot.entities || {}).some(e => {
                if (!e || !e.position || !e.name) return false;
                const lower = e.name.toLowerCase();
                return HOSTILE_KEYWORDS.some(k => lower.includes(k)) && pos.distanceTo(e.position) < 10;
            });

            if (danger) {
                triggerUrgent('hostile_within_10m');
            }
        }, 5000);
    }

    function stop() {
        savePersistentMemory(true);
        if (heartbeatTimer) {
            clearInterval(heartbeatTimer);
            heartbeatTimer = null;
        }
        if (reflexTimer) {
            clearInterval(reflexTimer);
            reflexTimer = null;
        }
    }

    function setEnabled(flag) {
        autonomyEnabled = !!flag;
        if (autonomyEnabled) {
            bot.chat(`เปิดระบบคิดวิเคราะห์อิสระ (${activeModel}) เรียบร้อยครับเจ้านาย!`);
        } else {
            bot.chat('ปิดโหมดคิดอิสระ เข้าสู่โหมดรอรับคำสั่งโดยตรงครับท่าน');
        }
        return `Autonomy ${autonomyEnabled ? 'enabled' : 'disabled'}`;
    }

    function setProactiveChat(flag) {
        proactiveChatEnabled = !!flag;
        if (proactiveChatEnabled) {
            bot.chat('เปิดโหมดชวนคุยอัตโนมัติแล้วครับเจ้านาย');
        } else {
            bot.chat('รับทราบ จะเงียบไว้ก่อนจนกว่าจะเรียกนะครับ');
        }
        return `Proactive chat ${proactiveChatEnabled ? 'enabled' : 'disabled'}`;
    }

    function notifyUserStop() {
        if (autonomyEnabled) {
            autonomyEnabled = false;
            console.log('[BRAIN] Autonomy paused because Boss issued STOP.');
        }
    }

    function getStatus() {
        return {
            backend: activeBackend,
            model: activeModel,
            ollama_fallback_model: OLLAMA_MODEL,
            ollama_url: OLLAMA_URL,
            ollama_online: ollamaOnline,
            autonomy_enabled: autonomyEnabled,
            proactive_chat_enabled: proactiveChatEnabled,
            is_thinking: isThinking,
            think_interval_ms: THINK_INTERVAL_MS,
            total_thoughts: totalThoughts,
            chat_history_length: chatHistory.length,
            time_info: getTimeAndDayInfo(),
            persistent_facts: persistentMemory.facts,
            last_thought: lastThought,
            recent_memory: recentMemory
        };
    }

    function reportStatus() {
        const st = getStatus();
        const modeText = st.autonomy_enabled ? 'เปิดโหมดอิสระ' : 'โหมดรอคำสั่ง';
        const lastAct = st.last_thought ? `${st.last_thought.action} (${st.last_thought.thought || '-'})` : 'ยังไม่มี';
        bot.chat(`[Sub-Cortex] โมเดล: ${st.model} | สถานะ: ${modeText} | คิดไปแล้ว ${st.total_thoughts} ครั้ง | ล่าสุด: ${lastAct}`);
        return st;
    }

    return {
        start,
        stop,
        setEnabled,
        setProactiveChat,
        notifyUserStop,
        thinkAndAct,
        maybeProactiveTalk,
        handleNaturalChat,
        triggerUrgent,
        notifyEvent,
        getStatus,
        reportStatus
    };
}

module.exports = { createBrain };
