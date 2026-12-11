-- Keep settings across player processes, even when the widget is closed.
local utils = require 'mp.utils'
local directory = utils.split_path(debug.getinfo(1, 'S').source:sub(2))
local path = utils.join_path(directory, 'playback-settings.json')
local settings = {}
local file = io.open(path, 'r')
if file then
    settings = utils.parse_json(file:read('*a')) or {}
    file:close()
end
if type(settings) ~= 'table' then settings = {} end

local limits = {speed = {0.01, 100}, volume = {0, 1000}}
local playing = false
local function restore()
    for name, range in pairs(limits) do
        local value = settings[name]
        if type(value) == 'number' and value >= range[1] and value <= range[2] then
            mp.set_property_number(name, value)
        end
    end
end
restore()
mp.register_event('file-loaded', function()
    -- File-specific options may have reset values since script initialization.
    restore()
    playing = true
end)
mp.register_event('end-file', function() playing = false end)
mp.register_event('shutdown', function() playing = false end)

for name, range in pairs(limits) do
    mp.observe_property(name, 'number', function(_, value)
        -- mpv can reset options while unloading a file; those are not user edits.
        if not playing then return end
        value = mp.get_property_number(name)
        if type(value) ~= 'number' or not (value >= range[1] and value <= range[2]) then return end
        if settings[name] == value then return end
        settings[name] = value
        local output, err = io.open(path, 'w')
        if output then
            output:write(utils.format_json(settings))
            output:close()
        else
            mp.msg.warn('Could not save playback settings: ' .. tostring(err))
        end
    end)
end

-- Track progress independently of the widget window.
local history_ok, history_error = pcall(dofile, utils.join_path(directory, 'watch-history.lua'))
if not history_ok then mp.msg.warn('Progress tracking unavailable: ' .. tostring(history_error)) end
local diagnostics_ok, diagnostics_error = pcall(dofile, utils.join_path(directory, 'player-diagnostics.lua'))
if not diagnostics_ok then mp.msg.warn('Player diagnostics unavailable: ' .. tostring(diagnostics_error)) end
