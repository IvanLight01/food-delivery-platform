import { useState } from 'react'
import ProductReviews from './ProductReviews'

// Компонент отображает одно блюдо
function ProductCard({ product, onAddToCart }) {
  // Управляем отображением блока отзывов
  const [showReviews, setShowReviews] = useState(false)

  return (
    <div className="product-card">
      {/* Фотография набора */}
      <div className="product-image">
        {product.image ? (
          <img src={product.image} alt={product.name} loading="lazy" />
        ) : (
          <div className="product-image-placeholder">🍽️</div>
        )}
      </div>{' '}
      {/* Название блюда */}
      <h3>{product.name}</h3>
      {/* Средний рейтинг и количество отзывов */}
      <div className="product-rating">
        {product.reviews_count > 0 ? (
          <>
            <span className="rating-star">★</span>

            <strong>{Number(product.average_rating).toFixed(1)}</strong>

            <span className="reviews-count">(Отзывов: {product.reviews_count})</span>
          </>
        ) : (
          <span className="reviews-count">Пока нет отзывов</span>
        )}
      </div>
      {/* Характеристики семейного набора */}
      <div className="product-details">
        {/* Вес или объём одного набора */}
        {product.weight != null && (
          <span>
            ⚖️ {product.weight} {product.unit}
          </span>
        )}

        {/* Примерное количество порций */}
        {product.servings != null && <span>🍽️ ≈ {product.servings} порции</span>}
      </div>
      {/* Краткое описание блюда */}
      <p className="product-description">{product.description}</p>
      {/* Цена блюда */}
      <p className="product-price">{product.price} ₽</p>
      {/* Кнопка добавления блюда в корзину */}
      <button
        type="button"
        className="add-to-cart-button"
        disabled={product.quantity === 0}
        onClick={() => onAddToCart(product)}
      >
        {product.quantity === 0 ? 'Нет в наличии' : 'В корзину'}
      </button>{' '}
      {/* Кнопка открытия и закрытия отзывов */}
      <button
        type="button"
        className="reviews-toggle"
        onClick={() => setShowReviews((prev) => !prev)}
      >
        {showReviews ? 'Скрыть отзывы' : 'Посмотреть отзывы'}
      </button>
      {/* Загружаем отзывы только при открытии блока */}
      {showReviews && <ProductReviews productId={product.id} />}
    </div>
  )
}

// Позволяет импортировать компонент в другие файлы
export default ProductCard
