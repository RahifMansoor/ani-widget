-- Local diagnostic events omit stream URLs, headers and cookies.
local utils = require 'mp.utils'
if mp.get_property_native('user-data/ani-widget-diagnostics') then return end
mp.set_property_native('user-data/ani-widget-diagnostics', true)
local directory = utils.split_path(debug.getinfo(1, 'S').source:sub(2))
local pid = mp.get_property_number('pid', 0)
local logdir = utils.join_path(directory, 'logs')
local events = utils.join_path(logdir, 'player-events.jsonl')
local logfile = mp.get_property('log-file', '')
if logfile == '' then
    logfile = utils.join_path(logdir, 'mpv-' .. os.date('%Y%m%d-%H%M%S') .. '-' .. tostring(pid) .. '.log')
    mp.set_property('log-file', logfile)
end
local title, position, duration
local function sample()
    title = mp.get_property('media-title') or title
    position = mp.get_property_number('time-pos') or position
    duration = mp.get_property_number('duration') or duration
end
local function record(kind, event)
    sample()
    local output = io.open(events, 'a')
    if not output then return end
    output:write(utils.format_json({time = os.date('!%Y-%m-%dT%H:%M:%SZ'), pid = pid,
        event = kind, reason = event and event.reason, error = event and event.error,
        title = title, position = position, duration = duration,
        speed = mp.get_property_number('speed'),
        buffering = mp.get_property_native('paused-for-cache'),
        log_file = logfile}) .. '\n')
    output:close()
end
mp.add_periodic_timer(1, sample)
mp.register_event('file-loaded', function() record('file-loaded') end)
mp.register_event('end-file', function(event) record('end-file', event) end)
mp.register_event('shutdown', function() record('shutdown') end)
record('diagnostics-attached')
