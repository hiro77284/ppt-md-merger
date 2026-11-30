-- filters/bookindex.lua
-- 巻末索引の印を出力形式ごとに lower する（docs/design_book_index.md）。
--   A: [語]{.index} / [語]{.index yomi=よみ key=見出し語}  … 中身は本文にそのまま出す
--   B: {{idx:見出し語}} / {{idx:見出し語:よみ}}            … 本文には何も出さない
--
--   Typst: 印の位置に #metadata("見出し語")<sem-index> を置く。索引ページ
--          （semantic_macros.typ の sem-bookindex）が query でページ番号を集める。
--          見出しの中の印は見出しの直後へ移す（目次・柱で見出しが再描画されると
--          metadata も増え、目次のページまで索引に載ってしまうため）。
--   その他: 印を外す（A は中身だけ残し、B は消す）。
--
-- 索引ページ {{printindex}} の展開は pandoc 段（Python）が行う。ここでは取り残しを消すだけ。
--
-- .index と一緒に書いたクラス（[語]{.term .index}）は残すので、本フィルタは
-- semantic-spans.lua より前に動かす（pandoc 段が -d より前に -L で渡す）。
-- 見出し語は Python 側（_bookindex.span_key）と同じになるよう、stringify した文字列の
-- スマート引用符・ダッシュを元の ASCII に戻し、空白の連続を 1 つにする。

local IS_TYPST = FORMAT == "typst"

local function normalize_key(s)
  s = s:gsub("\u{201C}", '"'):gsub("\u{201D}", '"')
  s = s:gsub("\u{2018}", "'"):gsub("\u{2019}", "'")
  s = s:gsub("\u{2014}", "---"):gsub("\u{2013}", "--"):gsub("\u{2026}", "...")
  s = s:gsub("%s+", " "):gsub("^ ", ""):gsub(" $", "")
  return s
end

local function typst_str(s)
  return '"' .. s:gsub("\\", "\\\\"):gsub('"', '\\"') .. '"'
end

local function mark_code(key)
  return "#metadata(" .. typst_str(key) .. ")<sem-index>"
end

-- 文字列（空白入り可）を Str / Space の並びに戻す
local function text_inlines(s)
  local out = pandoc.List()
  local first = true
  for word in s:gmatch("[^ ]+") do
    if not first then out:insert(pandoc.Space()) end
    out:insert(pandoc.Str(word))
    first = false
  end
  if s:sub(1, 1) == " " then out:insert(1, pandoc.Space()) end
  if #s > 0 and s:sub(-1) == " " then out:insert(pandoc.Space()) end
  return out
end

local function has_class(el, name)
  for _, c in ipairs(el.classes) do
    if c == name then return true end
  end
  return false
end

-- sink(key): 印の見出し語を受け取る。nil を返せばその場に何も置かない。
-- 返した Inline があればその場に置く（本文では metadata、見出しでは nil にして後で移す）。
local function make_filter(sink)
  local function span(el)
    if not has_class(el, "index") then return nil end
    local key = el.attributes["key"]
    if key and key ~= "" then
      key = normalize_key(key)
    else
      key = normalize_key(pandoc.utils.stringify(el.content))
    end
    local out = pandoc.List()
    if key ~= "" then
      local m = sink(key)
      if m then out:insert(m) end
    end
    local classes = pandoc.List()
    for _, c in ipairs(el.classes) do
      if c ~= "index" then classes:insert(c) end
    end
    local attrs = {}
    local n_attrs = 0
    for k, v in pairs(el.attributes) do
      if k ~= "key" and k ~= "yomi" then
        attrs[k] = v
        n_attrs = n_attrs + 1
      end
    end
    if #classes == 0 and n_attrs == 0 and el.identifier == "" then
      out:extend(el.content)
    else
      out:insert(pandoc.Span(el.content, pandoc.Attr(el.identifier, classes, attrs)))
    end
    return out
  end

  local function leaves(inls)
    local changed = false
    local out = pandoc.List()
    local i = 1
    while i <= #inls do
      local el = inls[i]
      if el.t == "Str" and el.text:find("{{idx:", 1, true) then
        -- {{idx:Abstract Syntax Tree}} のように空白で Str が割れるので、閉じ }} まで集める
        local buf = el.text
        local j = i
        -- 最後の {{idx: が閉じているか
        local function last_open_closed(b)
          local last, p = nil, 1
          while true do
            local s = b:find("{{idx:", p, true)
            if not s then break end
            last, p = s, s + 1
          end
          return b:find("}}", last, true) ~= nil
        end
        while not last_open_closed(buf) and j < #inls do
          local nx = inls[j + 1]
          if nx.t == "Str" then
            buf = buf .. nx.text
          elseif nx.t == "Space" or nx.t == "SoftBreak" then
            buf = buf .. " "
          else
            break
          end
          j = j + 1
        end
        local pos = 1
        while true do
          local s, e, body = buf:find("{{idx:(.-)}}", pos)
          if not s then break end
          if s > pos then out:extend(text_inlines(buf:sub(pos, s - 1))) end
          local key = body
          local colon = body:find(":", 1, true)
          if colon then key = body:sub(1, colon - 1) end
          key = normalize_key(key)
          if key ~= "" then
            local m = sink(key)
            if m then out:insert(m) end
          end
          pos = e + 1
        end
        if pos <= #buf then out:extend(text_inlines(buf:sub(pos))) end
        changed = true
        i = j + 1
      else
        out:insert(el)
        i = i + 1
      end
    end
    if changed then return out end
    return nil
  end

  return { Span = span, Inlines = leaves }
end

local inline_sink = function(key)
  if IS_TYPST then return pandoc.RawInline("typst", mark_code(key)) end
  return nil
end

function Pandoc(doc)
  -- 1) 見出し: 印を外し、Typst では直後に metadata のブロックを置く
  doc = doc:walk({
    Header = function(h)
      local keys = {}
      local f = make_filter(function(key)
        keys[#keys + 1] = key
        return nil
      end)
      h.content = h.content:walk(f)
      if IS_TYPST and #keys > 0 then
        local codes = {}
        for _, k in ipairs(keys) do codes[#codes + 1] = mark_code(k) end
        return { h, pandoc.RawBlock("typst", table.concat(codes, "\n")) }
      end
      return h
    end,
  })
  -- 2) 本文の印
  doc = doc:walk(make_filter(inline_sink))
  -- 3) 展開されずに残った {{printindex}} の段落は消す（pandoc 段が置き換える）
  doc = doc:walk({
    Para = function(p)
      if #p.content == 1 and p.content[1].t == "Str" and p.content[1].text == "{{printindex}}" then
        return {}
      end
      return nil
    end,
  })
  return doc
end
