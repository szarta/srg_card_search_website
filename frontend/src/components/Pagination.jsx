export default function Pagination({ currentPage, totalPages, onPageChange }) {
  return (
    <nav className="flex items-center justify-center gap-3 mt-6" aria-label="Pages">
      <button onClick={() => onPageChange(currentPage - 1)} disabled={currentPage === 1} className="btn">
        ← Previous
      </button>
      <span className="text-muted tabular-nums">{`Page ${currentPage} of ${totalPages}`}</span>
      <button
        onClick={() => onPageChange(currentPage + 1)}
        disabled={currentPage === totalPages}
        className="btn"
      >
        Next →
      </button>
    </nav>
  );
}
