import { useState } from 'react'
import './App.css'

interface Match {
  page: number | null
  start: number | null
  end: number | null
  snippet: string
  rationale: string
}

interface AnalysisResult {
  file: string
  pages: number
  results: Record<string, Match[]>
}
function App() {
  const [file, setFile] = useState<File | null>(null)
  const [pointersText, setPointersText] = useState('')
  const [pointersFile, setPointersFile] = useState<File | null>(null)
  const [useJsonFile, setUseJsonFile] = useState(false)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const [error, setError] = useState('')

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!file) {
      setError('Please choose a PDF file')
      return
    }
    if (useJsonFile && !pointersFile) {
      setError('Please choose a JSON file with pointers')
      return
    }
    
    setLoading(true)
    try {
      const form = new FormData()
      form.append('pdf', file)
      
      let endpoint = 'http://localhost:8000/analyze'
      if (useJsonFile && pointersFile) {
        form.append('pointers_file', pointersFile)
        endpoint = 'http://localhost:8000/analyze-with-json'
      } else {
        form.append('pointers', pointersText)
      }
      
      const res = await fetch(endpoint, {
        method: 'POST',
        body: form
      })
      if (!res.ok) {
        const t = await res.text()
        throw new Error(t || 'Server error')
      }
      const data = await res.json()
      setResult(data)
    } catch (err: any) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className='p-[24px]'>
      <h1 className='text-2xl font-bold mb-2'>PDF Facts Analyzer</h1>

      <form onSubmit={onSubmit}
      className='bg-gray-100 border-gray-300 border shadow-md rounded px-8 pt-6 pb-8 mb-4'>
        <div className='mb-4'>
          <label className='font-medium '>Choose PDF</label><br />
          <input
          className='mt-2 border border-gray-400 rounded p-2 cursor-pointer'
          type="file"
          accept="application/pdf"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </div>

        <div className='mb-4'>
          <label className='font-medium text-lg'>
            <input
            className='mr-2 '
            type="checkbox"
            checked={useJsonFile}
            onChange={(e) => setUseJsonFile(e.target.checked)}
            />
            Upload JSON file with pointers
          </label>
        </div>

        {useJsonFile ? (
          <div className='mb-4'>
            <label className='font-medium '>Choose JSON file</label><br />
            <input
            className='mt-2 border border-gray-400 rounded p-2 cursor-pointer'
            type="file"
            accept="application/json,.json"
            onChange={(e) => setPointersFile(e.target.files?.[0] || null)}
            />
          </div>
        ) : (
          <div className='mb-3'>
            <label className='font-medium'>Pointers (JSON array of strings)</label><br />
            <textarea
            className='mt-2 border border-gray-400 rounded p-2'
              value={pointersText}
              onChange={(e) => setPointersText(e.target.value)}
              rows={3}
              cols={80}
              placeholder='["List all dates", "Who signed?", "Total contract value?"]'
            />
          </div>
        )}

        <button
        className='bg-blue-500 hover:bg-blue-700 text-white font-medium py-1 px-3 rounded cursor-pointer'
         type="submit" disabled={loading}>
          {loading ? 'Analyzing...' : 'Submit'}
        </button>
      </form>

      {error && <div style={{ color: 'red', marginTop: 12 }}>{error}</div>}

      {result && (
        <div style={{ marginTop: 20 }}>
          <h2>Results for: {result.file}</h2>
          <div>Pages: {result.pages}</div>

          {Object.entries(result.results).map(([pointer, matches]) => (
            <div
              key={pointer}
              style={{
                border: '1px solid #ddd',
                padding: 10,
                marginTop: 12,
                borderRadius: 8,
                backgroundColor: '#fafafa'
              }}
            >
              <h3>{pointer}</h3>

              {matches && matches.length > 0 ? (
                matches.map((m, idx) => (
                  <div key={idx} style={{ marginBottom: 8 }}>
                    <div><strong>Page:</strong> {m.page ?? '—'}</div>
                    <div><strong>Offsets:</strong> {m.start ?? '—'} — {m.end ?? '—'}</div>
                    <details style={{ marginTop: 4 }}>
                      <summary>Snippet</summary>
                      <pre style={{
                        whiteSpace: 'pre-wrap',
                        background: '#fff',
                        padding: 8,
                        borderRadius: 6,
                        fontSize: 14
                      }}>
                        {m.snippet}
                      </pre>
                    </details>
                    <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
                      <em>{m.rationale}</em>
                    </div>
                  </div>
                ))
              ) : (
                <div>No matches found.</div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default App
