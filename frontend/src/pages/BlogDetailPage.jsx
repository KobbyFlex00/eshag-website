import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { blogService } from '../services/api';
import { Clock, Calendar, ArrowRight, BookOpen, User } from 'lucide-react';

// Turns the plain-text body typed in the Django admin into readable blocks:
// blank lines separate paragraphs, "1. Title" lines become headings,
// "- item" lines become bullet lists, and short questions become sub-headings.
function renderContent(text) {
  if (!text) return null;
  const blocks = text.replace(/\r\n?/g, '\n').split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);

  const withLabel = (item) => {
    const m = item.match(/^([^:]{2,60}):\s+(.+)$/);
    return m ? (
      <>
        <strong className="font-semibold text-slate-900 dark:text-white">{m[1]}:</strong> {m[2]}
      </>
    ) : item;
  };

  return blocks.map((block, i) => {
    const lines = block.split('\n').map((l) => l.trim()).filter(Boolean);
    if (lines.every((l) => /^[-•*]\s+/.test(l))) {
      return (
        <ul key={i} className="space-y-3 pl-1">
          {lines.map((l, j) => (
            <li key={j} className="flex gap-3">
              <span className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500" />
              <span>{withLabel(l.replace(/^[-•*]\s+/, ''))}</span>
            </li>
          ))}
        </ul>
      );
    }
    if (lines.length === 1 && block.length < 110 && !/[.:]$/.test(block)) {
      if (/^\d+[.)]\s+/.test(block)) {
        return (
          <h2 key={i} className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white pt-4 leading-snug">
            {block}
          </h2>
        );
      }
      if (block.length < 80) {
        return (
          <h3 key={i} className="text-lg sm:text-xl font-bold text-slate-900 dark:text-white pt-2 leading-snug">
            {block}
          </h3>
        );
      }
    }
    return (
      <p key={i} className="whitespace-pre-line">
        {block}
      </p>
    );
  });
}

export default function BlogDetailPage() {
  const { slug } = useParams();
  const [post, setPost] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    blogService.getPostBySlug(slug)
      .then(res => setPost(res.data))
      .catch(() => setPost(null))
      .finally(() => setLoading(false));
  }, [slug]);

  if (loading) return <div className="py-16 sm:py-24 text-center text-slate-500">Loading article...</div>;
  if (!post) return <div className="py-16 sm:py-24 text-center text-slate-700">Article not found.</div>;

  return (
    <article className="py-10 sm:py-16 space-y-8 sm:space-y-10 bg-slate-50 dark:bg-[#070C18] min-h-screen transition-colors">
      <div className="container-custom max-w-4xl">
        <Link to="/blog" className="text-xs font-semibold text-amber-600 uppercase tracking-wider hover:underline mb-4 inline-block">
          ← Back to Blog
        </Link>
        <h1 className="text-[1.75rem] sm:text-5xl font-bold text-slate-900 dark:text-white leading-tight mb-4 break-words">
          {post.title}
        </h1>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-500 dark:text-slate-400 pb-6 border-b border-slate-200 dark:border-slate-800">
          <span className="flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-300">
            <User className="w-3.5 h-3.5 text-amber-600" /> {post.author_name || 'ESHAG Editorial Team'}
          </span>
          <span>•</span>
          <span className="flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5 text-amber-600" /> {post.read_time_minutes} min read
          </span>
          <span>•</span>
          <span>{post.published_at ? new Date(post.published_at).toLocaleDateString() : 'Recent'}</span>
        </div>
      </div>

      {post.featured_image && (
        <div className="container-custom max-w-4xl">
          <div className="aspect-[16/10] sm:aspect-auto sm:h-96 rounded-2xl sm:rounded-3xl overflow-hidden bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
            <img src={post.featured_image} alt={post.title} className="w-full h-full object-cover" />
          </div>
        </div>
      )}

      <div className="container-custom max-w-4xl">
        <div className="bg-white dark:bg-slate-900/70 rounded-2xl sm:rounded-3xl p-5 sm:p-12 border border-slate-200 dark:border-slate-800 shadow-sm leading-relaxed text-slate-700 dark:text-slate-300 text-base sm:text-lg space-y-5">
          {renderContent(post.content)}
        </div>
      </div>
    </article>
  );
}