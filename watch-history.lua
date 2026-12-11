-- Local progress tracking: media URLs are deliberately excluded.
local utils = require 'mp.utils'
local directory = utils.split_path(debug.getinfo(1, 'S').source:sub(2))
local path = utils.join_path(directory, 'watch-history.json')
if mp.get_property_native('user-data/ani-widget-history') then return end
mp.set_property_native('user-data/ani-widget-history', true)
local function read_json(name)
    local file = io.open(name, 'r')
    if not file then return nil end
    local data = utils.parse_json(file:read('*a')); file:close()
    return type(data) == 'table' and data or nil
end
local saved = read_json(path) or read_json(path .. '.bak') or {}
local entries = type(saved.entries) == 'table' and saved.entries or {}
local entry, previous, clock_before, dirty
local function save()
    if not dirty then return end
    local old = io.open(path, 'r')
    if old then
        local data = old:read('*a'); old:close()
        if utils.parse_json(data) then
            local backup = io.open(path .. '.bak', 'w')
            if backup then backup:write(data); backup:close() end
        end
    end
    local file = io.open(path, 'w')
    if file then file:write(utils.format_json({version = 1, entries = entries})); file:close(); dirty = false end
end
local function context(title, episode)
    local info = utils.parse_json(os.getenv('ANI_WIDGET_RS_SESSION') or '') or read_json(utils.join_path(directory, 'rs-playing.json'))
    local provider = os.getenv('ANI_WIDGET_PROVIDER') or (info and info.provider) or 'Miruro'
    if provider ~= 'Miruro' and info and info.title == title and tostring(info.episode) == episode then return info end
    local file = io.open(utils.join_path(directory, 'playing.txt'), 'r')
    if file then
        local lines = {}
        for line in file:read('*a'):gmatch('[^\r\n]+') do table.insert(lines, line) end
        local id, name, ep, mode, quality = lines[1], lines[2], lines[3], lines[4], lines[5]
        file:close()
        if name == title and ep == episode then
            return {id = id, title = title, episode = episode, provider = 'Miruro', mode = mode, quality = quality}
        end
    end
    return {title = title, episode = episode, provider = provider, mode = 'sub', quality = 'best'}
end
local function begin()
    save()
    local title, episode = (mp.get_property('media-title') or ''):match('^(.*) Episode (%d+%.?%d*)$')
    entry, previous, clock_before = nil, nil, nil
    if not title then return end
    local info = context(title, episode)
    local key = info.provider .. '|' .. title .. '|' .. episode .. '|' .. (info.mode or 'sub')
    entry = entries[key] or {}
    for name, value in pairs(info) do entry[name] = value end
    entry.intervals = entry.intervals or {}
    entries[key] = entry
    dirty = true
end
local function sample()
    if not entry then return end
    local position = mp.get_property_number('time-pos')
    if not position then return end
    local duration = mp.get_property_number('duration') or entry.duration or 0
    local clock = mp.get_time()
    local paused = mp.get_property_native('pause') or mp.get_property_native('paused-for-cache')
    if previous and clock_before and not paused and not mp.get_property_native('seeking') then
        local delta = position - previous
        if delta > 0 and delta <= (clock - clock_before) * mp.get_property_number('speed', 1) + 1.5 then
            table.insert(entry.intervals, {previous, position})
            table.sort(entry.intervals, function(a, b) return a[1] < b[1] end)
            local merged = {}
            for _, interval in ipairs(entry.intervals) do
                local last = merged[#merged]
                if last and interval[1] <= last[2] + 0.2 then last[2] = math.max(last[2], interval[2])
                else table.insert(merged, {interval[1], interval[2]}) end
            end
            entry.intervals = merged
        end
    end
    local watched = 0
    for _, interval in ipairs(entry.intervals) do watched = watched + interval[2] - interval[1] end
    entry.position, entry.duration = math.max(0, position), duration
    entry.watched_seconds = duration > 0 and math.min(watched, duration) or watched
    entry.updated_at = os.time()
    entry.completed = duration > 0 and entry.watched_seconds / duration >= 0.9 or false
    previous, clock_before, dirty = position, clock, true
end
mp.register_event('file-loaded', begin)
mp.register_event('seek', function() previous, clock_before = nil, nil end)
mp.register_event('end-file', function() sample(); save(); entry = nil end)
mp.register_event('shutdown', function() sample(); save() end)
mp.observe_property('pause', 'bool', function() sample(); save() end)
mp.add_periodic_timer(1, sample)
mp.add_periodic_timer(5, save)
if mp.get_property_number('duration') then begin(); sample(); save() end
