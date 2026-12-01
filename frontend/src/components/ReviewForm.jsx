import { useState, useEffect, useRef } from 'react'
import { getProductReviews, saveReview } from '../services/api'

function ReviewForm({ productId, customerId, accessToken, onRefreshToken, onReviewSaved }) {
  // ID существующего отзыва
  const [reviewId, setReviewId] = useState(null)

  // Оценка и комментарий покупателя
  const [rating, setRating] = useState(5)
  const [comment, setComment] = useState('')

  // Состояния загрузки и сохранения
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  // Сообщения для покупателя
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Защита от повторной отправки
  const savingRef = useRef(false)

  // Проверяем наличие собственного отзыва
  useEffect(() => {
    let cancelled = false

    async function loadReview() {
      try {
        const reviews = await getProductReviews(productId)

        // Ищем отзыв текущего покупателя
        const ownReview = reviews.find((review) => review.customer === customerId)

        if (!cancelled && ownReview) {
          setReviewId(ownReview.id)
          setRating(ownReview.rating)
          setComment(ownReview.comment)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message)
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    loadReview()

    return () => {
      cancelled = true
    }
  }, [productId, customerId])

  // Отправляем отзыв на сервер
  async function handleSubmit(event) {
    event.preventDefault()

    if (savingRef.current) return

    savingRef.current = true
    setSaving(true)
    setError('')
    setSuccess('')

    const reviewData = {
      product: productId,
      rating: rating,
      comment: comment.trim(),
    }

    try {
      let savedReview

      try {
        // Первая попытка сохранения
        savedReview = await saveReview(accessToken, reviewData, reviewId)
      } catch (err) {
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        // Обновляем истёкший токен
        const newToken = await onRefreshToken()

        if (!newToken) {
          throw new Error('Не удалось обновить авторизацию')
        }

        // Повторяем запрос
        savedReview = await saveReview(newToken, reviewData, reviewId)
      }

      // Запоминаем ID сохранённого отзыва
      setReviewId(savedReview.id)
      setSuccess('Отзыв успешно сохранён!')
      // Сообщаем родительскому компоненту
      // о необходимости обновить каталог
      onReviewSaved?.()
    } catch (err) {
      setError(err.message)
    } finally {
      savingRef.current = false
      setSaving(false)
    }
  }

  if (loading) {
    return <p>Загрузка отзыва...</p>
  }

  if (error && !reviewId && !success && !rating) {
    return <p className="review-error">{error}</p>
  }

  return (
    <form className="review-form" onSubmit={handleSubmit}>
      <h4>{reviewId ? 'Редактировать отзыв' : 'Оцените блюдо'}</h4>

      {/* Выбор количества звёзд */}
      <div className="review-rating-select">
        {[1, 2, 3, 4, 5].map((star) => (
          <button
            key={star}
            type="button"
            className={star <= rating ? 'star active' : 'star'}
            onClick={() => setRating(star)}
            disabled={saving}
            aria-label={`Оценка ${star} из 5`}
            aria-pressed={star === rating}
          >
            {star <= rating ? '★' : '☆'}
          </button>
        ))}
      </div>

      <p>Ваша оценка: {rating} из 5</p>

      {/* Комментарий необязателен */}
      <textarea
        value={comment}
        onChange={(event) => setComment(event.target.value)}
        placeholder="Расскажите, понравилось ли вам блюдо..."
        rows={3}
        disabled={saving}
      />

      <button type="submit" disabled={saving}>
        {saving ? 'Сохраняем...' : reviewId ? 'Сохранить изменения' : 'Опубликовать отзыв'}
      </button>

      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}

      {success && (
        <p className="review-success" role="status">
          {success}
        </p>
      )}
    </form>
  )
}

export default ReviewForm
