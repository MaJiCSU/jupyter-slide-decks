"""Files written into a new deck folder. They are only created if missing,
so you can edit them in the deck folder and qdeck will leave them alone."""

FORMAT_YML = """\
# Shared Quarto settings, used by deck.qmd and by every slide preview.
# qdeck creates this file once and never overwrites it: edit freely.
format:
  revealjs:
    theme: {theme}
    width: 1280
    height: 720
    slide-number: true
    include-after-body: _reader-notes.html
    # Mermaid diagrams as pre-rendered SVG (same as the pptx image; text
    # fits its boxes). Remove for live mermaid.js rendering.
    mermaid-format: svg
    # mermaid:
    #   theme: neutral        # default / neutral / dark / forest
  pptx:
    slide-level: 2
    filters: [quarto, _qdeck.lua]   # tidies diagram slides
    # reference-doc: template.pptx   # restyle the pptx output
"""

# Reader notes ("slide-doc" text): hidden while presenting; a button or the
# R key slides a panel in from the right showing the current slide's notes.
READER_NOTES_HTML = """\
<style>
  .reveal .slides .reader-notes { display: none !important; }
  #qd-reader-btn {
    position: fixed; top: 14px; right: 14px; z-index: 40;
    font: 600 13px/1 system-ui, sans-serif; letter-spacing: .02em;
    padding: 7px 11px; border-radius: 16px; cursor: pointer;
    background: rgba(255,255,255,.85); color: #2a5db0;
    border: 1px solid #2a5db0; opacity: .55; transition: opacity .2s;
  }
  #qd-reader-btn:hover, #qd-reader-btn.on { opacity: 1; }
  #qd-reader-btn.on { background: #2a5db0; color: #fff; }
  #qd-reader-panel {
    position: fixed; top: 0; right: 0; bottom: 0; z-index: 35;
    width: min(38vw, 560px); box-sizing: border-box;
    padding: 64px 28px 28px; overflow-y: auto;
    background: #fdfdfb; color: #222; border-left: 5px solid #2a5db0;
    box-shadow: -8px 0 24px rgba(0,0,0,.18);
    font: 400 clamp(14px, 1.25vw, 19px)/1.5 system-ui, sans-serif;
    text-align: left;
    transform: translateX(105%); transition: transform .35s ease;
  }
  #qd-reader-panel.on { transform: none; }
  #qd-reader-panel h1, #qd-reader-panel h2, #qd-reader-panel h3 { font-size: 1.15em; margin: .8em 0 .3em; }
  #qd-reader-panel ul { padding-left: 1.2em; }
  #qd-reader-panel table { border-collapse: collapse; font-size: .9em; }
  #qd-reader-panel td, #qd-reader-panel th { border-bottom: 1px solid #ddd; padding: 3px 8px; }
  @media print { #qd-reader-btn, #qd-reader-panel { display: none; } }
</style>
<button id="qd-reader-btn" title="Reader notes (R)">Notes</button>
<div id="qd-reader-panel" aria-live="polite"></div>
<script>
(function () {
  function init() {
    var btn = document.getElementById('qd-reader-btn');
    var panel = document.getElementById('qd-reader-panel');
    var open = false;
    function current() {
      var s = Reveal.getCurrentSlide();
      return s ? s.querySelector('.reader-notes') : null;
    }
    function update() {
      var notes = current();
      btn.style.display = notes ? '' : 'none';
      panel.innerHTML = notes ? notes.innerHTML : '';
      var on = open && !!notes;
      panel.classList.toggle('on', on);
      btn.classList.toggle('on', on);
    }
    function toggle() { open = !open; update(); }
    btn.addEventListener('click', function (e) { e.stopPropagation(); toggle(); });
    Reveal.addKeyBinding({ keyCode: 82, key: 'R', description: 'Toggle reader notes' }, toggle);
    Reveal.on('slidechanged', update);
    update();
  }
  function whenReady() {
    if (!window.Reveal) return;
    if (Reveal.isReady()) init(); else Reveal.on('ready', init);
  }
  if (document.readyState === 'complete') whenReady();
  else window.addEventListener('load', whenReady);
})();
</script>
"""

# pandoc filter referenced from _format.yml
QDECK_LUA = """\
-- qdeck pandoc filter.
-- pptx: Quarto wraps rendered diagrams (mermaid, graphviz) in raw HTML
-- <figure> tags, which pandoc treats as text, so the slide gets the
-- "Content with Caption" layout and an empty text box. Drop those tags.
if FORMAT:match("pptx") then
  function RawInline(el)
    if el.format == "html" and el.text:match("^%s*</?figure") then
      return {}
    end
  end
  local function is_gap(x)
    return x.t == "SoftBreak" or x.t == "Space" or x.t == "LineBreak"
  end
  function Para(el)
    local c = el.content
    while #c > 0 and is_gap(c[1]) do c:remove(1) end
    while #c > 0 and is_gap(c[#c]) do c:remove(#c) end
    if #c == 0 then return {} end
    el.content = c
    return el
  end
end
"""
