import { useState } from 'react'
import {
  useOpenCodePermissions,
  useOpenCodeQuestions,
  useOpenCodeRuntimeExtras,
} from '@assistant-ui/react-opencode'
import { HelpCircle, ShieldAlert } from 'lucide-react'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

export function OpenCodeInteractionsBar() {
  const { pending: permissions, reply: replyPermission } =
    useOpenCodePermissions()
  const questions = useOpenCodeQuestions()
  const [busyId, setBusyId] = useState<string | null>(null)

  if (permissions.length === 0 && questions.length === 0) {
    return null
  }

  return (
    <div className='space-y-2 border-t bg-muted/30 px-4 py-3'>
      {permissions.map((perm) => {
        const isBusy = busyId === perm.id
        return (
          <Alert key={perm.id} className='border-amber-300 bg-amber-50/70'>
            <ShieldAlert className='size-4 text-amber-700' />
            <AlertTitle className='flex flex-wrap items-center gap-2 text-sm text-amber-950'>
              <span>Yêu cầu cấp quyền thực thi</span>
              <Badge variant='outline' className='font-mono text-xs'>
                {perm.permission}
              </Badge>
            </AlertTitle>
            <AlertDescription className='mt-1.5 space-y-2 text-xs text-amber-900'>
              {perm.patterns.length > 0 && (
                <div className='rounded border border-amber-200 bg-background px-2.5 py-1.5 font-mono text-xs'>
                  {perm.patterns.join(', ')}
                </div>
              )}
              <div className='flex flex-wrap gap-2'>
                <Button
                  size='sm'
                  variant='default'
                  disabled={isBusy}
                  onClick={async () => {
                    setBusyId(perm.id)
                    try {
                      await replyPermission(perm.id, 'once')
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Cho phép 1 lần
                </Button>
                <Button
                  size='sm'
                  variant='secondary'
                  disabled={isBusy}
                  onClick={async () => {
                    setBusyId(perm.id)
                    try {
                      await replyPermission(perm.id, 'always')
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Luôn cho phép
                </Button>
                <Button
                  size='sm'
                  variant='destructive'
                  disabled={isBusy}
                  onClick={async () => {
                    setBusyId(perm.id)
                    try {
                      await replyPermission(perm.id, 'reject')
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Từ chối
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )
      })}

      {questions.length > 0 && <QuestionList questions={questions} />}
    </div>
  )
}

function QuestionList({
  questions,
}: {
  questions: ReturnType<typeof useOpenCodeQuestions>
}) {
  const extras = useOpenCodeRuntimeExtras()
  const [busyId, setBusyId] = useState<string | null>(null)
  const [answersByQst, setAnswersByQst] = useState<Record<string, string[]>>(
    {}
  )

  return (
    <>
      {questions.map((qst) => {
        const isBusy = busyId === qst.id
        const currentSelected = answersByQst[qst.id] ?? []
        return (
          <Alert key={qst.id} className='border-blue-200 bg-blue-50/70'>
            <HelpCircle className='size-4 text-blue-700' />
            <AlertTitle className='text-sm text-blue-950'>
              Câu hỏi xác nhận từ tác nhân OpenCode
            </AlertTitle>
            <AlertDescription className='mt-2 space-y-3 text-xs text-blue-950'>
              {qst.questions.map((item, idx) => (
                <div key={idx} className='space-y-1.5'>
                  <p className='font-medium'>{item.question}</p>
                  {item.options && item.options.length > 0 && (
                    <div className='flex flex-wrap gap-1.5'>
                      {item.options.map((opt) => {
                        const active = currentSelected.includes(opt.label)
                        return (
                          <Button
                            key={opt.label}
                            type='button'
                            size='sm'
                            variant={active ? 'default' : 'outline'}
                            className='h-auto py-1 text-xs'
                            onClick={() => {
                              setAnswersByQst((prev) => ({
                                ...prev,
                                [qst.id]: item.multiple
                                  ? active
                                    ? currentSelected.filter(
                                        (x) => x !== opt.label
                                      )
                                    : [...currentSelected, opt.label]
                                  : [opt.label],
                              }))
                            }}
                          >
                            {opt.label}
                          </Button>
                        )
                      })}
                    </div>
                  )}
                  {item.custom && (
                    <Input
                      placeholder='Hoặc nhập câu trả lời tùy chỉnh...'
                      className='h-8 bg-background text-xs'
                      value={currentSelected[0] ?? ''}
                      onChange={(e) =>
                        setAnswersByQst((prev) => ({
                          ...prev,
                          [qst.id]: e.target.value ? [e.target.value] : [],
                        }))
                      }
                    />
                  )}
                </div>
              ))}
              <div className='flex flex-wrap gap-2'>
                <Button
                  size='sm'
                  disabled={isBusy || currentSelected.length === 0}
                  onClick={async () => {
                    setBusyId(qst.id)
                    try {
                      await extras.replyToQuestion(qst.id, [currentSelected])
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Gửi câu trả lời
                </Button>
                <Button
                  size='sm'
                  variant='outline'
                  disabled={isBusy}
                  onClick={async () => {
                    setBusyId(qst.id)
                    try {
                      await extras.rejectQuestion(qst.id)
                    } finally {
                      setBusyId(null)
                    }
                  }}
                >
                  Bỏ qua / Từ chối
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        )
      })}
    </>
  )
}
