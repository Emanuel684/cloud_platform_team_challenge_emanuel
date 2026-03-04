import { useState, useEffect, useCallback, useMemo } from 'react';
import { getTasks, deleteTask, getUsers } from '../api';
import { useAuth } from '../context/AuthContext';
import TaskModal from '../components/TaskModal';
import Navbar from '../components/Navbar';
import './TasksPage.css';

function isOverdue(task) {
  if (!task.due_date) return false;
  if (task.status === 'done') return false;
  const due = new Date(task.due_date);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return due < today;
}

const STATUS_LABELS = {
  todo: 'To Do',
  in_progress: 'In Progress',
  done: 'Done',
};

const STATUS_COLORS = {
  todo: 'badge-todo',
  in_progress: 'badge-progress',
  done: 'badge-done',
};

export default function TasksPage() {
  const { user } = useAuth();
  const [tasks, setTasks] = useState([]);
  const [users, setUsers] = useState([]);  const [statusFilter, setStatusFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchInput, setSearchInput] = useState('');  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [modalOpen, setModalOpen] = useState(false);  const [editingTask, setEditingTask] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [overdueDismissed, setOverdueDismissed] = useState(false);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const PAGE_SIZE = 10;

  const overdueTasks = useMemo(() => tasks.filter(isOverdue), [tasks]);  const fetchTasks = useCallback(async () => {
    setLoading(true);
    setError('');
    setOverdueDismissed(false);
    try {
      const resp = await getTasks(statusFilter || undefined, searchQuery || undefined, page, PAGE_SIZE);
      setTasks(resp.data.items);
      setHasNext(resp.data.has_next);
    } catch {
      setError('Failed to load tasks. Please try again.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, searchQuery, page]);

  useEffect(() => { fetchTasks(); }, [fetchTasks]);

  useEffect(() => {
    getUsers().then((r) => setUsers(r.data)).catch(() => {});
  }, []);

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this task?')) return;
    setDeletingId(id);
    try {
      await deleteTask(id);
      setTasks((prev) => prev.filter((t) => t.id !== id));
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to delete task.');
    } finally {
      setDeletingId(null);
    }
  };

  const openCreate = () => { setEditingTask(null); setModalOpen(true); };
  const openEdit = (task) => { setEditingTask(task); setModalOpen(true); };

  const handleModalSuccess = (savedTask) => {
    setTasks((prev) => {
      const idx = prev.findIndex((t) => t.id === savedTask.id);
      if (idx >= 0) {
        const updated = [...prev];
        updated[idx] = savedTask;
        return updated;
      }
      return [savedTask, ...prev];
    });
    setModalOpen(false);
  };

  const getUserName = (id) => users.find((u) => u.id === id)?.username ?? `#${id}`;

  return (
    <>
      <Navbar />
      <main className="tasks-main">
        {/* Header row */}
        <div className="tasks-header">
          <div>
            <h2 className="tasks-title">Tasks</h2>
            <p className="tasks-sub">
              {user?.role === 'owner' ? 'Showing all tasks' : 'Showing your tasks'}
            </p>
          </div>
          <button className="btn btn-primary" onClick={openCreate}>＋ New Task</button>
        </div>        {/* Filter bar */}
        <div className="filter-bar">
          <span className="filter-label">Filter by status:</span>
          {['', 'todo', 'in_progress', 'done'].map((s) => (
            <button
              key={s}
              className={`filter-btn ${statusFilter === s ? 'active' : ''}`}
              onClick={() => { setStatusFilter(s); setPage(1); }}
            >
              {s === '' ? 'All' : STATUS_LABELS[s]}
            </button>
          ))}
        </div>

        {/* Search bar */}
        <form className="search-bar" onSubmit={(e) => { e.preventDefault(); setSearchQuery(searchInput); setPage(1); }}>
          <input
            type="text"
            className="search-input"
            placeholder="Search tasks by title…"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <button type="submit" className="btn btn-primary btn-sm">Search</button>
          {searchQuery && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => { setSearchInput(''); setSearchQuery(''); setPage(1); }}
            >
              Clear
            </button>
          )}        </form>

        {/* Overdue alert */}
        {!loading && overdueTasks.length > 0 && !overdueDismissed && (
          <div className="overdue-alert">
            <div className="overdue-alert-content">
              <span className="overdue-alert-icon">⚠️</span>
              <div>
                <strong>{overdueTasks.length} overdue task{overdueTasks.length > 1 ? 's' : ''}!</strong>
                <ul className="overdue-alert-list">
                  {overdueTasks.slice(0, 5).map((t) => (
                    <li key={t.id}>
                      <span className="overdue-task-name">{t.title}</span>
                      <span className="overdue-task-date">
                        due {new Date(t.due_date).toLocaleDateString()}
                      </span>
                    </li>
                  ))}
                  {overdueTasks.length > 5 && (
                    <li className="overdue-more">…and {overdueTasks.length - 5} more</li>
                  )}
                </ul>
              </div>
            </div>
            <button
              className="overdue-alert-dismiss"
              onClick={() => setOverdueDismissed(true)}
              title="Dismiss"
            >✕</button>
          </div>
        )}

        {/* Content */}
        {error && <div className="alert alert-error">{error}</div>}

        {loading ? (
          <div className="spinner-center"><div className="spinner" /></div>
        ) : tasks.length === 0 ? (
          <div className="empty-state">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="#d1d5db" strokeWidth="1.5">
              <rect x="3" y="3" width="18" height="18" rx="3"/>
              <path d="M9 12l2 2 4-4"/>
            </svg>
            <p>No tasks found. Create one!</p>
          </div>
        ) : (
          <div className="tasks-grid">
            {tasks.map((task) => (
              <div key={task.id} className={`task-card ${isOverdue(task) ? 'task-card-overdue' : ''}`}>
                <div className="task-card-header">
                  <span className={`badge ${STATUS_COLORS[task.status]}`}>
                    {STATUS_LABELS[task.status]}
                  </span>
                  <div className="task-actions">
                    <button
                      className="icon-btn edit"
                      title="Edit"
                      onClick={() => openEdit(task)}
                    >✎</button>
                    <button
                      className="icon-btn delete"
                      title="Delete"
                      disabled={deletingId === task.id}
                      onClick={() => handleDelete(task.id)}
                    >✕</button>
                  </div>
                </div>

                <h3 className="task-title">{task.title}</h3>
                {task.description && (
                  <p className="task-desc">{task.description}</p>
                )}

                <div className="task-meta">
                  <span title="Creator">👤 {getUserName(task.creator_id)}</span>                  {task.due_date && (
                    <span title="Due date" className={isOverdue(task) ? 'due-overdue' : ''}>
                      📅 {new Date(task.due_date).toLocaleDateString()}
                      {isOverdue(task) && ' (overdue)'}
                    </span>
                  )}
                </div>

                {task.assigned_users?.length > 0 && (
                  <div className="task-assignees">
                    {task.assigned_users.map((u) => (
                      <span key={u.id} className="assignee-chip">{u.username}</span>
                    ))}
                  </div>
                )}
              </div>
            ))}          </div>
        )}

        {/* Pagination controls */}
        {!loading && tasks.length > 0 && (
          <div className="pagination-bar">
            <button
              className="btn btn-secondary btn-sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              ← Previous
            </button>
            <span className="pagination-info">Page {page}</span>
            <button
              className="btn btn-secondary btn-sm"
              disabled={!hasNext}
              onClick={() => setPage((p) => p + 1)}
            >
              Next →
            </button>
          </div>
        )}
      </main>

      {modalOpen && (
        <TaskModal
          task={editingTask}
          users={users}
          onSuccess={handleModalSuccess}
          onClose={() => setModalOpen(false)}
        />
      )}
    </>
  );
}
