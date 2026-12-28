-- Text table reader, template parser, and register filler (extracted from text.lua).
local P = {}
local FOLDERS = {"../../../WSE/CoopCampaign/", "%storage%/"}
local tables = {}
local plain
local function read(code)
  if type(code) ~= "string" or not code:match("^%l%l%l?$") then return nil end
  if tables[code] then return tables[code] end
  -- v56b: %storage% of a game is a folder in Documents, only that of a server lies beside the game. Until v56 the lists
  -- were looked for there, so no player ever had a translation. From here WSE2 may read everything below the game folder.
  local file
  for _, folder in ipairs(FOLDERS) do
    file = io.open(folder .. "coop_text_" .. code .. ".txt", "rb")
    if file then break end
  end
  if not file then return nil end
  local all = file:read("*a")
  file:close()
  local text, order = {}, {}
  for key, line in all:gmatch("([^|\r\n]+)|([^\r\n]*)") do
    if text[key] == nil then order[#order + 1] = key end
    text[key] = line
  end
  tables[code] = {text = text, order = order}
  return tables[code]
end

-- A text becomes a list: strings, {reg = name}, {ask = name, yes = list, no = list}.
local function parse(line)
  local list, at, from = {}, 1, 1
  local function plain(upto) if upto >= from then list[#list + 1] = line:sub(from, upto) end end
  while true do
    local open = line:find("{", at, true)
    if not open then break end
    local depth, i, ask, colon, slash = 1, open + 1, nil, nil, nil
    while depth > 0 do
      local c = line:byte(i)
      if not c then return nil end
      if c == 123 then depth = depth + 1
      elseif c == 125 then depth = depth - 1
      elseif depth == 1 then
        if c == 63 and not ask then ask = i
        elseif c == 58 and ask and not colon then colon = i
        elseif c == 47 and not ask and not slash then slash = i end
      end
      i = i + 1
    end
    plain(open - 1)
    local inside = line:sub(open + 1, i - 2)
    if inside:match("^reg%d+$") or inside:match("^s%d+$") or inside == "playername" then
      list[#list + 1] = {reg = inside}
    elseif inside:match("^[!%*]+$") then -- marks of the translators
    elseif ask then
      local name = line:sub(open + 1, ask - 1)
      local stop = colon or (i - 1)
      local yes, no = parse(line:sub(ask + 1, stop - 1)), parse(line:sub(stop + 1, i - 2))
      if not (yes and no and name:match("^%w+$")) then return nil end
      list[#list + 1] = {ask = name, yes = yes, no = no}
    elseif slash then
      list[#list + 1] = {ask = "sex", yes = {line:sub(open + 1, slash - 1)}, no = {line:sub(slash + 1, i - 2)}}
    else
      return nil
    end
    at, from = i, i
  end
  plain(#line)
  return list
end

-- Every way to read the text: {parts = strings and registers, answers = {ask = true or false}}
local function readings(list)
  local out = {{parts = {}, answers = {}}}
  local function extend(items)
    for _, item in ipairs(items) do
      if type(item) == "string" then
        for _, way in ipairs(out) do
          local n = #way.parts
          if type(way.parts[n]) == "string" then way.parts[n] = way.parts[n] .. item else way.parts[n + 1] = item end
        end
      elseif item.reg then
        for _, way in ipairs(out) do way.parts[#way.parts + 1] = item end
      else
        local before, both = out, {}
        for _, answer in ipairs({true, false}) do
          out = {}
          for _, way in ipairs(before) do
            if way.answers[item.ask] == nil or way.answers[item.ask] == answer then
              local parts, answers = {}, {}
              for i, v in ipairs(way.parts) do parts[i] = v end
              for k, v in pairs(way.answers) do answers[k] = v end
              answers[item.ask] = answer
              out[#out + 1] = {parts = parts, answers = answers}
            end
          end
          extend(answer and item.yes or item.no)
          for _, way in ipairs(out) do both[#both + 1] = way end
          if #both > 64 then break end
        end
        out = both
      end
    end
  end
  extend(list)
  return out
end

local function pattern(parts)
  local out, regs, size = {"^"}, {}, 0
  for _, part in ipairs(parts) do
    if type(part) == "string" then
      out[#out + 1] = part:gsub("%p", "%%%0")
      size = size + #part
    else
      regs[#regs + 1] = part.reg
      out[#out + 1] = part.reg:sub(1, 3) == "reg" and "(%-?%d+)" or "(.-)"
    end
  end
  out[#out + 1] = "$"
  return table.concat(out), regs, size
end

-- The longest piece that is in the line whatever the registers hold.
local function anchor(list)
  local best = ""
  for _, item in ipairs(list) do if type(item) == "string" and #item > #best then best = item end end
  return best
end

-- A text with its registers filled. Nothing when it needs one that the other language does not name, unless loose.
local function fill(list, held, answers, loose)
  local out = {}
  for _, item in ipairs(list) do
    if type(item) == "string" then out[#out + 1] = item
    elseif item.reg then
      if held[item.reg] == nil and not loose then return nil end
      out[#out + 1] = held[item.reg] or ""
    else
      local answer = answers[item.ask]
      if answer == nil and held[item.ask] then answer = tonumber(held[item.ask]) ~= 0 end
      if answer == nil then answer = true end
      local inside = fill(answer and item.yes or item.no, held, answers, loose)
      if not inside then return nil end
      out[#out + 1] = inside
    end
  end
  return table.concat(out)
end

plain = function(text)
  return text:find("{", 1, true) and fill(parse(text) or {text}, {}, {}, true) or text
end
P.read = read
P.parse = parse
P.readings = readings
P.pattern = pattern
P.anchor = anchor
P.fill = fill
P.plain = plain
P.set_table = function(code, tbl) tables[code] = tbl end
P.reset_tables = function() tables = {} end
return P
