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
for name, range in pairs(limits) do
    local value = settings[name]
    if type(value) == 'number' and value >= range[1] and value <= range[2] then
        mp.set_property_number(name, value)
    end
end

for name, range in pairs(limits) do
    mp.observe_property(name, 'number', function(_, value)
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
