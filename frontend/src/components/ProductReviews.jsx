import { useState, useEffect } from 'react'
import { getProductReviews } from '../services/api'

function ProductReviews({ productId }) {
  // Список отзывов
  const [reviews, setReviews] = useState([])
  // Состояние загрузки
  const [loading, setLoading] = useState(true)
  // Сообщение об ошибке
  const [error, setError] = useState('')

  // Загружаем отзывы при открытии компонента
  useEffect(() => {
    let cancelled = false

    async function loadReviews() {
      setLoading(true)
      setError('')

      try {
        const data = await getProductReviews(productId)

        if (!cancelled) {
          setReviews(data)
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

    loadReviews()

    // Не обновляем состояние после закрытия компонента
    return () => {
      cancelled = true
    }
  }, [productId])

  // Показываем состояние загрузки
  if (loading) {
    return <p>Загрузка отзывов...</p>
  }

  // Показываем ошибку сервера
  if (error) {
    return <p className="review-error">{error}</p>
  }

  // Если опубликованных отзывов нет
  if (reviews.length === 0) {
    return <p>Пока нет отзывов</p>
  }

  // Отображаем опубликованные отзывы
  return (
    <div className="product-reviews">
      {reviews.map((review) => (
        <div className="review-item" key={review.id}>
          <strong>{review.customer_name}</strong>

          <div className="review-stars">
            {'★'.repeat(review.rating)}
            {'☆'.repeat(5 - review.rating)}
          </div>

          {review.comment && <p>{review.comment}</p>}

          <small>{new Date(review.created_at).toLocaleDateString('ru-RU')}</small>
        </div>
      ))}
    </div>
  )
}

export default ProductReviews
