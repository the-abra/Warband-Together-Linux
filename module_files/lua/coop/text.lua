-- Texts of the server in the language of this player (matching engine).
local function load_parse()
  local ok, m = pcall(require, "coop.text_parse")
  if ok and m then return m end
  ok, m = pcall(require, "lua.coop.text_parse")
  if ok and m then return m end
  error("cannot load coop.text_parse")
end

local P = load_parse()
local read, parse, readings, pattern, anchor, fill, plain = P.read, P.parse, P.readings, P.pattern, P.anchor, P.fill, P.plain
local M = {}

local MAX_MEMO, WIDE, NARROW, SPOTS = 6000, 6, 3, 10
local SIGNS = {["。"] = true, ["！"] = true, ["？"] = true}
local english, index, memo, memo_count, target = nil, nil, {}, 0, nil
local short, cut, sure = {}, false, {}
local tables = {}

local function build(host, own)
  local exact, forms, count, names = {}, {}, {}, {}
  local function add(key, line)
    local mine = own.text[key] or english.text[key]
    if not mine or line == "" then return end
    line, mine = line:match("^%s*(.-)%s*$"), mine:match("^%s*(.-)%s*$") -- v61b: the spaces round it come from the line itself
    if line == "" or mine == "" then return end
    if not line:find("{", 1, true) then
      if exact[line] == nil or exact[line] == line then exact[line] = plain(mine) end
      if mine ~= line and #line > 3 and not mine:find("{", 1, true) and (key:match("^trp_") or key:match("^p_") or key:match("^fac_")) then names[line] = names[line] or mine end
      return
    end
    local list = parse(line)
    if not list or #list == 0 then return end
    if not line:find("{reg%d+}") and not line:find("{s%d+}") and not line:find("{playername}", 1, true) then -- a few words to choose from
      local said, ways = parse(mine), readings(list)
      for _, way in ipairs(said and #ways <= 8 and ways or {}) do
        local text = fill(said, {}, way.answers)
        if text and #way.parts == 1 and way.parts[1] ~= "" and exact[way.parts[1]] == nil then exact[way.parts[1]] = text end
      end
      return
    end
    local piece = anchor(list)
    if not piece:find("[%w\128-\255]") then return end -- "{s1}: {s2}" fits everything
    local width = #piece >= WIDE and WIDE or (#piece >= NARROW and NARROW or 0)
    if width == 0 then return end
    local spots, last = {}, #piece - width
    local steps = math.min(SPOTS - 1, last)
    for i = 0, steps do
      local spot = piece:sub(1 + (steps > 0 and math.floor(last * i / steps) or 0), nil):sub(1, width)
      spots[#spots + 1] = spot
      count[spot] = (count[spot] or 0) + 1
    end
    forms[#forms + 1] = {list = list, mine = mine, spots = spots}
  end
  for _, key in ipairs(host.order) do add(key, host.text[key]) end
  if host ~= english then
    for _, key in ipairs(english.order) do if host.text[key] == nil then add(key, english.text[key]) end end
  end
  local at = {}
  for _, form in ipairs(forms) do
    local best
    for _, spot in ipairs(form.spots) do if not best or count[spot] < count[best] then best = spot end end
    form.spots = nil
    at[best] = at[best] or {}
    table.insert(at[best], form)
  end
  return {exact = exact, at = at, names = names}
end

local translate

local function by_form(line, depth, least, strict) -- strict: what stands in the registers has to be known as well
  local found, seen = {}, {}
  for _, width in ipairs({WIDE, NARROW}) do
    for i = 1, #line - width + 1 do
      local here = index.at[line:sub(i, i + width - 1)]
      if here and not seen[here] then
        seen[here] = true
        for _, form in ipairs(here) do
          form.ways = form.ways or readings(form.list)
          for _, way in ipairs(form.ways) do
            if not way.pattern then way.pattern, way.regs, way.size = pattern(way.parts) end
            if #way.regs <= 30 and way.size <= #line and way.size >= least then
              local got = {line:match(way.pattern)}
              if got[1] then
                local held, same = {}, true
                for k, name in ipairs(way.regs) do
                  if held[name] ~= nil and held[name] ~= got[k] then same = false end
                  held[name] = got[k]
                end
                if same then found[#found + 1] = {size = way.size, holes = #way.regs, held = held, answers = way.answers, form = form, at = #found} end
              end
            end
          end
        end
      end
    end
  end
  table.sort(found, function(a, b)
    if a.size ~= b.size then return a.size > b.size end
    if a.holes ~= b.holes then return a.holes < b.holes end
    return a.at < b.at
  end)
  local function said(one, loose)
    one.form.said = one.form.said or parse(one.form.mine) or {}
    local held = {}
    for name, value in pairs(one.held) do
      held[name] = name:sub(1, 3) == "reg" and value or translate(value, depth + 1)
      if strict and name:sub(1, 3) ~= "reg" and not sure[value] then return nil end
    end
    return #one.form.said > 0 and fill(one.form.said, held, one.answers, loose) or nil
  end
  for _, one in ipairs(found) do
    if one.size * 3 < found[1].size * 2 then break end -- another text that only happens to fit
    local text = said(one, false)
    if text then return text end
  end
  local rest = found[1] and said(found[1], true)
  return rest and rest:gsub("  +", " ") or nil
end

-- Names inside a line that nothing else recognises.
local function by_names(line)
  local words, out, i = {}, {}, 1
  for gap, word in line:gmatch("([%s%p]*)([%w\128-\255'%-]*)") do
    if gap ~= "" or word ~= "" then words[#words + 1] = {gap, word} end
  end
  while i <= #words do
    local long = 0
    local text = words[i][2]
    local best
    if index.names[text] then long, best = 1, index.names[text] end
    for n = 1, 12 do -- in Chinese every sign is a word
      local next_ = words[i + n]
      if not next_ or next_[1] ~= " " then break end
      text = text .. " " .. next_[2]
      if index.names[text] then long, best = n + 1, index.names[text] end
    end
    out[#out + 1] = words[i][1] .. (best or words[i][2])
    i = i + math.max(long, 1)
  end
  return table.concat(out)
end

-- Lines put together from several texts: one after the other, or a name and what belongs to it.
local function by_pieces(line, depth, complete) -- complete: only when every sentence is known
  local function split(mark, keep, whole) -- whole: no half sentence in one language and half in the other
    local out, from, any, left = {}, 1, false, false
    local function say(piece)
      local text = piece == "" and piece or translate(piece, depth + 1)
      if text ~= piece then any = true elseif piece:find("%S%s+%S+%s+%S") then left = true end
      return text
    end
    while true do
      local a, b = line:find(mark, from)
      if not a then break end
      out[#out + 1] = say(line:sub(from, a - 1 + keep)) .. line:sub(a + keep, b)
      from = b + 1
    end
    if from == 1 then return nil end
    out[#out + 1] = say(line:sub(from))
    return any and not (whole and left) and table.concat(out) or nil
  end
  -- v61b: sentence after sentence. A text of the game may have several of them: the longest one that is known counts.
  local function sentences()
    local out, piece, gap, from, any, all, glued = {}, {}, {}, 1, false, true, 0
    while #piece < 60 do
      local a, b = line:find("[%.!%?\128-\255] +", from)
      while a and line:byte(a) > 127 and not SIGNS[line:sub(a - 2, a)] do a, b = line:find("[%.!%?\128-\255] +", b + 1) end
      if not a then break end
      piece[#piece + 1], gap[#gap + 1] = line:sub(from, a), line:sub(a + 1, b)
      from = b + 1
    end
    if from == 1 then return nil end
    if from <= #line then piece[#piece + 1], gap[#gap + 1] = line:sub(from), "" end
    local i = 1
    while i <= #piece do
      local function run(j)
        local text = piece[i]
        for k = i + 1, j do text = text .. gap[k - 1] .. piece[k] end
        return text
      end
      local said, last = nil, i
      for j = math.min(#piece, i + 7), i, -1 do
        said = index.exact[run(j)]
        if said then last = j; break end
      end
      if not said then
        said = translate(piece[i], depth + 1)
        if not sure[piece[i]] then
          for j = math.min(#piece, i + 3), i + 1, -1 do
            local text = run(j)
            local more = by_form(text, depth + 1, #text * 0.5)
            if more then said, last = more, j; break end
          end
          if last == i then -- two texts with no full stop between them ("... is unbearable The walls, ...")
            local at = piece[i]:find(" ", 1, true)
            while at and last == i do
              for j = math.min(#piece, i + 7), i, -1 do
                local text = run(j)
                local rest, first = index.exact[text:sub(at + 1)], text:sub(1, at - 1)
                if rest and #text - at > 20 then
                  local head = translate(first, depth + 1)
                  if sure[first] then said, last, all = head .. " " .. rest, j, all; glued = i; break end
                end
              end
              if glued == i then break end
              at = piece[i]:find(" ", at + 1, true)
            end
          end
          if last == i and glued ~= i and piece[i]:find("[%a\128-\255]") then all = false end
        end
      end
      if said ~= run(last) then any = true end
      out[#out + 1] = said:match("^(.-)%s*$") .. gap[last]
      i = last + 1
    end
    if complete and not all then return nil end
    return any and table.concat(out) or nil, all
  end
  if complete then return sentences() end
  return split("%^+", 0) or sentences() or split(": +", 0) or split(", +", 0, true)
end

translate = function(line, depth)
  if line == "" or not line:find("[%a\128-\255]") then return line end
  local known = memo[line]
  if known then return known end
  if depth > 6 then cut = true; return line end
  local once = short[line]
  if once and once[2] <= depth then cut = true; return once[1] end
  local before = cut
  cut = false
  local said = index.exact[line]
  local known_text = said ~= nil
  if not said then
    local lead, middle, tail = line:match("^(%s*)(.-)(%s*)$")
    local base, mark = middle:match("^(.-)([%.!%?:,]+)$")
    local told, number = middle:match("^(.-%S)(%s*%(%-?%d+%)[%.!%?:,]*)$") -- "The populace is opposed to you (3)."
    if index.exact[middle] then said, known_text = lead .. index.exact[middle] .. tail, true
    elseif base and index.exact[base] then said, known_text = lead .. index.exact[base] .. mark .. tail, true
    elseif told and index.exact[told] then said, known_text = lead .. index.exact[told] .. number .. tail, true
    elseif #line <= 4000 then
      if middle ~= line then
        said = lead .. translate(middle, depth + 1) .. tail
        known_text = sure[middle]
      else
        said = not line:find("^", 1, true) and by_pieces(line, depth, true) or by_form(line, depth, #line * 0.3) or by_form(line, depth, NARROW, true)
        known_text = said ~= nil
        said = said or by_pieces(line, depth) or by_form(line, depth, 10) or by_names(line)
      end
    end
  end
  said = said or line
  if memo_count >= MAX_MEMO then memo, memo_count, sure = {}, 0, {} end
  if known_text then sure[line] = true end
  if not cut or depth == 0 then memo[line], memo_count = said, memo_count + 1 else short[line] = {said, depth} end
  cut = cut or before
  return said
end

-- The language of the server and of this game. Returns 1 when lines have to be translated.
function M.start(host, own)
  local pair = tostring(host) .. ">" .. tostring(own)
  if target == pair then return index and 1 or 0 end
  target, index, memo, memo_count, sure = pair, nil, {}, 0, {}
  if host == own then return 0 end
  english = read("en")
  if not english then return 0 end
  local from, to = read(host), read(own)
  if not (from and to) then return 0 end
  index = build(from, to)
  tables = {en = english}; P.reset_tables(); P.set_table("en", english)
  return 1
end

function M.say(line)
  if not index or type(line) ~= "string" then return line end
  cut, short = false, {}
  -- WSE can return actual line breaks from the string register. The CSV
  -- templates and the dialogue assembler use ^. Keep the original if unknown.
  if line:find("[\r\n]") then
    local normalized = line:gsub("\r\n", "^"):gsub("[\r\n]", "^")
    local ok, said = pcall(translate, normalized, 0)
    if not ok or said == normalized then return line end
    local sep = line:match("\r\n") or line:match("[\r\n]")
    return (said:gsub("%^", sep))
  end
  local ok, said = pcall(translate, line, 0)
  return ok and said or line
end

-- A companion's introduction has three paragraphs, a retelling only the last two.
-- The client uses its own Native strings even if the launcher's lists are absent.
function M.story(line)
  if type(line) ~= "string" then return 0, 0, "" end
  local head, place, rest = line:match("^WTstory([ab]):(%d+)(.*)$")
  if not head or #place > 5 then return 0, 0, "" end
  local sep = "[%^\r\n]+"
  local parts = (head == "a" and sep .. "WTstoryb:" .. place or "") .. sep .. "WTstoryc:" .. place
  local tail = rest:match("^" .. parts .. "(.*)$")
  if not tail or (tail ~= "" and not tail:match("^" .. sep)) then return 0, 0, "" end
  return head == "a" and 1 or 2, tonumber(place), M.say(tail)
end

function M.on() return index and 1 or 0 end

-- A save keeps the names it was made with. In which language is the first castle called like this?
function M.world(place, own)
  local here = read(own)
  if type(place) ~= "string" or place == "" or not here or here.text.p_castle_1 == place then tables = {}; P.reset_tables(); return 0 end
  for _, code in ipairs({"tr", "en", "cns", "pl", "de", "fr", "es", "ru"}) do
    local list = code ~= own and read(code)
    if list and list.text.p_castle_1 == place then return M.start(code, own) end
  end
  tables = {}; P.reset_tables()
  return 0
end

function M.stop() target, index, memo, memo_count, tables, sure = nil, nil, {}, 0, {}, {}; P.reset_tables() end

return M
