import { useEffect, useRef, useState } from 'react'

import { getOrderMessages, sendOrderMessage, getOrderMessageImage } from '../services/api'

// Компонент для отображения защищённой фотографии
function ChatImage({ imageUrl, accessToken, onRefreshToken }) {
  const [src, setSrc] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    let objectUrl = null

    async function loadImage() {
      setError('')
      setSrc('')

      try {
        let blob

        try {
          // Получаем фотографию с текущим JWT
          blob = await getOrderMessageImage(accessToken, imageUrl)
        } catch (err) {
          if (err.message !== 'ACCESS_TOKEN_INVALID') {
            throw err
          }

          // Обновляем просроченный JWT
          const newToken = await onRefreshToken()

          blob = await getOrderMessageImage(newToken, imageUrl)
        }

        // Если компонент уже закрыт,не создаём временный URL
        if (cancelled) return

        // Создаём временную ссылку на изображение
        objectUrl = URL.createObjectURL(blob)

        setSrc(objectUrl)
      } catch (err) {
        if (!cancelled) {
          setError(err.message)
        }
      }
    }

    loadImage()

    // Освобождаем ресурсы при закрытии компонента
    return () => {
      cancelled = true //Запрещает обновлять уже закрытый компонент

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl) //Освобождает занимаемую файлом память
      }
    }
  }, [imageUrl, accessToken, onRefreshToken])

  if (error) {
    return <p className="chat-error">{error}</p>
  }

  if (!src) {
    return <p>Загрузка фотографии...</p>
  }

  return <img src={src} alt="Фотография из переписки" className="chat-image" />
}

export default function OrderChat({ orderId, accessToken, currentUserId, onRefreshToken }) {
  // История переписки
  const [messages, setMessages] = useState([])
  // Текст нового сообщения
  const [text, setText] = useState('')
  // Выбранная фотография
  const [image, setImage] = useState(null)
  // Состояния загрузки и отправки
  const [isLoading, setIsLoading] = useState(true)
  const [isSending, setIsSending] = useState(false)
  // Ошибки загрузки и отправки
  const [loadError, setLoadError] = useState('')
  const [sendError, setSendError] = useState('')

  // Ссылки на элементы интерфейса
  const fileInputRef = useRef(null)
  const messagesEndRef = useRef(null)
  // Защита от двойной отправки
  const sendingRef = useRef(false)
  // Храним актуальные данные авторизации
  const authRef = useRef({
    accessToken,
    onRefreshToken,
  })

  useEffect(() => {
    authRef.current = {
      accessToken,
      onRefreshToken,
    }
  }, [accessToken, onRefreshToken])

  // Загружаем переписку и автоматически обновляем её
  useEffect(() => {
    let cancelled = false
    let timeoutId

    async function loadMessages() {
      try {
        let data

        const auth = authRef.current

        try {
          data = await getOrderMessages(auth.accessToken, orderId)
        } catch (err) {
          if (err.message !== 'ACCESS_TOKEN_INVALID') {
            throw err
          }

          const newToken = await auth.onRefreshToken()

          data = await getOrderMessages(newToken, orderId)
        }

        if (!cancelled) {
          // Объединяем полученные сообщения с текущими.
          // Это защищает от потери только что отправленного
          // сообщения при одновременном обновлении чата.
          setMessages((previous) => {
            const merged = new Map(previous.map((item) => [item.id, item]))

            data.forEach((item) => {
              merged.set(item.id, item)
            })

            return Array.from(merged.values()).sort((a, b) => a.id - b.id)
          })

          setLoadError('')
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err.message)
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false)

          // Следующий запрос только после завершения
          // предыдущего — не создаём очередь запросов
          timeoutId = setTimeout(loadMessages, 5000)
        }
      }
    }

    loadMessages()

    // Останавливаем обновление при закрытии чата
    return () => {
      cancelled = true
      clearTimeout(timeoutId)
    }
  }, [orderId])

  // Прокручиваем чат при появлении новых сообщений
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'nearest',
    })
  }, [messages.length])

  // Проверяем выбранную фотографию
  function handleImageChange(event) {
    const file = event.target.files[0]

    setImage(null)
    setSendError('')

    if (!file) return

    const allowedTypes = ['image/jpeg', 'image/png', 'image/webp']

    // Проверяем формат
    if (!allowedTypes.includes(file.type)) {
      setSendError('Разрешены только JPG, PNG и WEBP')
      event.target.value = ''
      return
    }

    // Проверяем размер файла
    if (file.size > 5 * 1024 * 1024) {
      setSendError('Фотография не должна превышать 5 МБ')
      event.target.value = ''
      return
    }

    setImage(file)
  }

  // Отправляем сообщение
  async function handleSubmit(event) {
    event.preventDefault()

    // Не отправляем пустое сообщение
    if (!text.trim() && !image) return

    // Запрещаем повторное нажатие
    if (sendingRef.current) return

    sendingRef.current = true
    setIsSending(true)
    setSendError('')

    try {
      let message

      try {
        message = await sendOrderMessage(accessToken, orderId, text, image)
      } catch (err) {
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        const newToken = await onRefreshToken()

        message = await sendOrderMessage(newToken, orderId, text, image)
      }

      // Добавляем новое сообщение без ожидания
      // следующего автоматического запроса
      setMessages((previous) => {
        if (previous.some((item) => item.id === message.id)) {
          return previous
        }

        return [...previous, message].sort((a, b) => a.id - b.id)
      })

      // Очищаем форму после успешной отправки
      setText('')
      setImage(null)

      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    } catch (err) {
      setSendError(err.message)
    } finally {
      sendingRef.current = false
      setIsSending(false)
    }
  }

  return (
    <section className="order-chat">
      <h3>Чат по заказу №{orderId}</h3>

      {loadError && <p className="chat-error">{loadError}</p>}

      <div className="chat-messages">
        {isLoading && <p>Загрузка переписки...</p>}

        {!isLoading && messages.length === 0 && (
          <p className="chat-empty">Здесь пока нет сообщений. Начните переписку!</p>
        )}

        {messages.map((message) => {
          // Определяем, своё это сообщение или чужое
          const isOwn = Number(message.sender) === Number(currentUserId)

          return (
            <article
              key={message.id}
              className={`chat-message ${isOwn ? 'chat-own' : 'chat-other'}`}
            >
              <div className="chat-sender">{isOwn ? 'Вы' : message.sender_name}</div>

              {message.text && <p className="chat-text">{message.text}</p>}

              {message.image_url && (
                <ChatImage
                  imageUrl={message.image_url}
                  accessToken={accessToken}
                  onRefreshToken={onRefreshToken}
                />
              )}

              <time className="chat-time">
                {new Date(message.created_at).toLocaleString('ru-RU', {
                  day: '2-digit',
                  month: '2-digit',
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </time>
            </article>
          )
        })}

        <div ref={messagesEndRef} />
      </div>

      {sendError && <p className="chat-error">{sendError}</p>}

      <form className="chat-form" onSubmit={handleSubmit}>
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Введите сообщение..."
          maxLength={2000}
          rows={3}
          disabled={isSending}
        />

        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={handleImageChange}
          disabled={isSending}
        />

        {image && (
          <div className="chat-attachment">
            <span>📎 {image.name}</span>

            <button
              type="button"
              disabled={isSending}
              onClick={() => {
                setImage(null)

                if (fileInputRef.current) {
                  fileInputRef.current.value = ''
                }
              }}
            >
              Удалить фото
            </button>
          </div>
        )}

        <button type="submit" disabled={isSending || (!text.trim() && !image)}>
          {isSending ? 'Отправляем...' : 'Отправить'}
        </button>
      </form>
    </section>
  )
}
