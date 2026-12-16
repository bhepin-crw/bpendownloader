"""Shows exactly what the extractor does to XenForo [spoiler] / [quote] / [code] BBCode."""
import archiver

PAGE = '''
<html><body>
<article class="message--post js-post" id="post-123" data-postid="123">
  <div class="message-name"><a class="username">Pilot</a></div>
  <time datetime="2026-01-02T03:04:05Z">Jan 2, 2026</time>
  <div class="message-content"><div class="bbWrapper">
    <p>Lead-in text with <strong>bold</strong> and <a href="https://example.com/x">a link</a>.</p>
    <div class="bbCodeBlock block-collapse bbCodeBlock-spacer" data-attributes="title=Spoiler">
      <div class="block-row">
        <div class="block-collapse-header">
          <span class="block-title">Spoiler:</span>
          <span class="block-explain">Click to expand</span>
        </div>
        <div class="block-content">
          <div class="block-inner">
            <div class="bbCodeBlock-expand"><p>THE SECRET FLEET NAME IS HALCYON.</p></div>
          </div>
        </div>
      </div>
    </div>
    <blockquote class="bbCodeBlock"><div class="block-row"><div class="block-inner">
      <p>Quoted line.</p></div></div></blockquote>
    <pre class="bbCodeBlock"><code class="bbCodeBlock">print("hi")</code></pre>
    <div class="bbCodeBlock"><div class="block-row"><div class="block-inner">
      <img src="https://example.com/pic.jpg" alt="pic" data-url="https://example.com/pic.jpg">
    </div></div></div>
    <iframe src="https://www.youtube.com/embed/xyz"></iframe>
  </div></div>
</article>
</body></html>
'''

posts = archiver.extract_posts_from_html(PAGE, 'https://example.com/t/1/')
p = posts[0]
print('AUTHOR:', p['author'])
print('DATE  :', p['date'])
print('POSTID:', p['id'])
print('--- KEPT POST HTML ---')
print(p['html'])
print('--- CHECKS ---')
h = p['html']
for label, needle in [
    ('spoiler container kept', 'block-collapse'),
    ('spoiler header kept', 'block-collapse-header'),
    ('spoiler text kept', 'HALCYON'),
    ('"click to expand" text kept', 'Click to expand'),
    ('quote block kept', 'bbCodeBlock'),
    ('quoted text kept', 'Quoted line'),
    ('code block kept', 'print("hi")'),
    ('inline image kept', 'pic.jpg'),
    ('youtube iframe removed', 'youtube.com'),
]:
    print(f"  {'YES' if needle in h else 'NO '}  {label}")
