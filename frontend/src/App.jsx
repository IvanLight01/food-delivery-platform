import { useEffect, useState } from 'react'
import './App.css'
import ProductList from './components/ProductList'
import Cart from './components/Cart'
import LoginForm from './components/LoginForm'
import RegisterForm from './components/RegisterForm'
import CheckoutForm from './components/CheckoutForm'
import OrderHistory from './components/OrderHistory'
import {
  getProducts,
  loginUser,
  getProfile,
  logoutUser,
  registerUser,
  refreshAccessToken,
} from './services/api'
import useCart from './hooks/useCart'
import heroFood from './assets/hero-food.webp'

function App() {
  // Список блюд, полученных от Django
  const [products, setProducts] = useState([])
  // Получаем корзину из пользовательского хука
  const {
    cart,
    setCart,
    handleAddToCart,
    handleDecreaseQuantity,
    syncCartWithProducts,
    clearCart,
  } = useCart()
  // Состояние загрузки
  const [loading, setLoading] = useState(true)
  // Сообщение об ошибке
  const [error, setError] = useState('')
  // Храним access-токен текущего пользователя
  // Пока только в памяти React, без localStorage
  const [accessToken, setAccessToken] = useState(null)
  // Refresh-токен потребуется для выхода из аккаунта
  const [refreshToken, setRefreshToken] = useState(null)
  // Данные авторизованного пользователя
  // null означает, что профиль пока не загружен
  const [profile, setProfile] = useState(null)
  // Сообщение об ошибке выхода из аккаунта
  const [logoutError, setLogoutError] = useState('')
  // Сообщение об ошибке загрузки профиля
  const [profileError, setProfileError] = useState('')
  // Какая форма сейчас открыта:
  // 'login' — вход, 'register' — регистрация
  const [authMode, setAuthMode] = useState('login')
  // Сообщение после успешной регистрации
  const [registrationMessage, setRegistrationMessage] = useState('')
  // Счётчик для обновления истории после оформления заказа
  const [ordersRefreshKey, setOrdersRefreshKey] = useState(0)
  // Управляет открытием окна авторизации
  const [isAuthOpen, setIsAuthOpen] = useState(false)
  // Управляет открытием боковой панели корзины
  const [isCartOpen, setIsCartOpen] = useState(false)
  // Управляет открытием окна оформления заказа
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false)

  // Переходим от корзины к оформлению заказа
  function handleOpenCheckout() {
    // Не открываем оформление для пустой корзины
    if (cart.length === 0) {
      return
    }

    // Закрываем боковую корзину
    setIsCartOpen(false)

    // Открываем окно оформления
    setIsCheckoutOpen(true)
  }

  // Выполняется после успешного входа через LoginForm
  // Получаем токены от LoginForm и загружаем профиль
  async function handleLoginSuccess(tokens) {
    // Очищаем данные предыдущей попытки
    setProfile(null)

    // Сохраняем access-токен
    setAccessToken(tokens.access)
    // Сохраняем refresh-токен
    setRefreshToken(tokens.refresh)

    try {
      // Обращаемся к Django за данными пользователя
      // Передаём оба токена напрямую из ответа Django
      const userData = await getProfileWithRefresh(tokens.access, tokens.refresh)
      // Записываем профиль в состояние React
      setProfile(userData)
      // Пользователь вошёл — уведомление о регистрации больше не нужно
      setRegistrationMessage('')
      // Закрываем окно только после успешной загрузки профиля
      setIsAuthOpen(false)
    } catch (err) {
      // Сбрасываем авторизацию
      setAccessToken(null)
      setRefreshToken(null)

      // Передаём ошибку вызывающей функции в LoginForm.jsx
      throw err
    }
  }

  // Обновляем Access Token с помощью Refresh Token
  // Получаем Refresh Token через параметр функции
  async function handleRefreshToken(currentRefreshToken) {
    try {
      // Используем переданный токен, а не состояние текущего рендера
      const data = await refreshAccessToken(currentRefreshToken)

      // Сохраняем новый access-токен в состоянии React
      setAccessToken(data.access)

      // Возвращаем новый токен для дальнейшего использования
      return data.access
    } catch (err) {
      // Пока только сообщаем об ошибке в консоли
      console.error('Ошибка обновления токена:', err)

      // Передаём ошибку вызывающему коду
      throw err
    }
  }

  // Получаем профиль, при необходимости обновляя Access Token
  async function getProfileWithRefresh(token, currentRefreshToken) {
    try {
      // Сначала пробуем получить профиль с текущим токеном
      return await getProfile(token)
    } catch (err) {
      // Если ошибка не связана с авторизацией — передаём её дальше
      if (err.message !== 'ACCESS_TOKEN_INVALID') {
        throw err
      }

      // При ошибке 401 пробуем обновить Access Token
      // Передаём Refresh Token напрямую в функцию обновления
      const newAccessToken = await handleRefreshToken(currentRefreshToken)
      // Повторяем запрос профиля с новым токеном
      return await getProfile(newAccessToken)
    }
  }

  // Обрабатываем выход пользователя из аккаунта
  async function handleLogout() {
    // Убираем сообщение от предыдущей попытки
    setLogoutError('')

    try {
      // Просим Django отозвать refresh-токен
      await logoutUser(accessToken, refreshToken)

      // Удаляем токены из памяти React
      setAccessToken(null)
      setRefreshToken(null)

      // Очищаем данные пользователя
      setProfile(null)
    } catch (err) {
      // Если выход не удался, показываем ошибку
      setLogoutError(err.message)
    }
  }

  // Вызывается после успешной регистрации
  function handleRegisterSuccess() {
    // Показываем сообщение пользователю
    setRegistrationMessage('✅ Регистрация прошла успешно! Теперь войдите в аккаунт.')

    // Переключаем интерфейс на форму входа
    setAuthMode('login')
  }

  // Переключаем форму входа или регистрации
  // Здесь mode — параметр функции. Он принимает 'login' или 'register
  function handleAuthModeChange(mode) {
    // Запоминаем выбранную форму
    setAuthMode(mode)

    // Удаляем старое уведомление о регистрации
    setRegistrationMessage('')
  }

  useEffect(() => {
    // Получаем блюда после открытия страницы
    async function loadProducts() {
      try {
        // Загружаем блюда из Django
        const data = await getProducts()
        // Обновляем список блюд
        setProducts(data)
        // Проверяем корзину по актуальнымостаткам
        // проверка находится в useCart.js
        syncCartWithProducts(data)
      } catch (err) {
        // Заполняем ошибку
        setError(err.message)
      } finally {
        // Завершаем загрузку
        setLoading(false)
      }
    }
    // Вызываем функцию загрузки
    loadProducts()
  }, [])

  return (
    <div className="app">
      {/* Главная шапка сайта */}
      <header className="site-header">
        {/* Название платформы */}
        <a href="#home" className="site-logo">
          <span className="site-logo-icon">🍽️</span>
          <span>Food Platform</span>
        </a>

        {/* Навигация по разделам */}
        <nav className="site-nav" aria-label="Основная навигация">
          <a href="#home">Главная</a>
          <a href="#menu">Меню</a>
          <a href="#promotions">Акции</a>
          <a href="#about">О нас</a>
        </nav>

        {/* Корзина */}
        {/* Открываем боковую корзину */}
        <button type="button" className="header-cart" onClick={() => setIsCartOpen(true)}>
          🛒 Корзина
          <span className="cart-badge">
            {cart.reduce((total, item) => total + item.quantityInCart, 0)}
          </span>
        </button>

        {/*  Информация об авторизованном пользователе */}
        {profile && (
          <div className="header-user">
            <span>👤 {profile.username}</span>

            {/* Кнопка выхода из аккаунта */}
            <button type="button" onClick={handleLogout}>
              Выйти
            </button>
          </div>
        )}

        {/* Кнопка входа для гостей */}
        {!profile && (
          <button type="button" className="header-login" onClick={() => setIsAuthOpen(true)}>
            Войти
          </button>
        )}
      </header>
      {/* Главный рекламный баннер */}
      <section className="hero" id="home">
        <div className="hero-content">
          <span className="hero-label">🍃 Готовим с душой</span>

          <h1>Вкусная еда, приготовленная с кайфом</h1>

          <p>
            Домашние и ресторанные блюда от независимого повара. Выбирайте любимые вкусы и
            заказывайте с доставкой.
          </p>

          <a href="#menu" className="hero-button">
            Посмотреть меню →
          </a>
        </div>

        <div className="hero-image">
          <img src={heroFood} alt="Красиво сервированный стол с домашними блюдами" />
        </div>
      </section>
      {/* Форма авторизации пользователя */}
      {/* Передаём дочернему компоненту функцию через props */}
      {/* Формы показываем, только если пользователь не вошёл */}
      {/* Формы авторизации показываются только при открытом окне */}
      {!profile && isAuthOpen && (
        <div className="auth-overlay" onClick={() => setIsAuthOpen(false)}>
          <section
            className="auth-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Вход и регистрация"

            onClick={(event) => event.stopPropagation()}
          >
            {/* Кнопка закрытия окна */}
            <button
              type="button"
              className="auth-close"
              onClick={() => setIsAuthOpen(false)}
              aria-label="Закрыть окно"
            >
              ×
            </button>

            {/* Переключатель форм авторизации */}
            <div className="auth-tabs">
              <button
                type="button"
                className={authMode === 'login' ? 'auth-tab active' : 'auth-tab'}
                onClick={() => handleAuthModeChange('login')}
              >
                Вход
              </button>

              <button
                type="button"
                className={authMode === 'register' ? 'auth-tab active' : 'auth-tab'}
                onClick={() => handleAuthModeChange('register')}
              >
                Регистрация
              </button>
            </div>

            {/* Отображаем только выбранную форму */}
            {authMode === 'login' ? (
              <>
                {/* Сообщение отображается после успешной регистрации */}
                {registrationMessage && <p role="status">{registrationMessage}</p>}

                {/* Форма входа */}
                <LoginForm onLoginSuccess={handleLoginSuccess} />
              </>
            ) : (
              <RegisterForm onRegisterSuccess={handleRegisterSuccess} />
            )}
          </section>
        </div>
      )}
      {/* Показываем ошибку выхода, если она возникла */}
      {logoutError && <p role="alert">❌ {logoutError}</p>}
      <main>
        {/* Заголовок каталога */}
        <div className="menu-heading">
          <div>
            <span className="menu-label">🍃 Выбирайте любимое</span>
            <h2 id="menu">Наше меню</h2>
            <p>Свежие блюда, приготовленные специально для вас</p>
          </div>

          <span className="menu-count">{products.length} блюд в меню</span>
        </div>

        {loading && <p>Загружаем блюда...</p>}

        {error && <p>Ошибка: {error}</p>}

        {!loading && !error && products.length === 0 && <p>Пока нет доступных блюд.</p>}

        <ProductList products={products} onAddToCart={handleAddToCart} />

        {/* Передаём токен авторизованного пользователя */}
        {profile && (
          <OrderHistory
            accessToken={accessToken}
            onRefreshToken={() => handleRefreshToken(refreshToken)}
            refreshKey={ordersRefreshKey}
          />
        )}
      </main>
      {/* Модальное окно оформления заказа */}
      {isCheckoutOpen && (
        <div className="checkout-overlay" onClick={() => setIsCheckoutOpen(false)}>
          <section
            className="checkout-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Оформление заказа"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              className="checkout-close"
              onClick={() => setIsCheckoutOpen(false)}
              aria-label="Закрыть оформление"
            >
              ×
            </button>
            {/* Форма оформления заказа */}
            <CheckoutForm
              cartItems={cart}
              accessToken={accessToken}
              onOrderSuccess={() => {
                // Очищаем корзину после подтверждения заказа Django
                clearCart()

                // Обновляем историю заказов
                setOrdersRefreshKey((prev) => prev + 1)
              }}
              onRefreshToken={() => handleRefreshToken(refreshToken)}
            />{' '}
          </section>
        </div>
      )}
      {/* Выдвижная корзина справа */}
      {isCartOpen && (
        <div className="cart-overlay" onClick={() => setIsCartOpen(false)}>
          <aside
            className="cart-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Корзина покупателя"
            onClick={(event) => event.stopPropagation()}
          >
            {/* Закрытие боковой панели */}
            <button
              type="button"
              className="cart-close"
              onClick={() => setIsCartOpen(false)}
              aria-label="Закрыть корзину"
            >
              ×
            </button>

            {/* Используем существующую корзину */}
            <Cart
              cart={cart}
              onIncrease={handleAddToCart}
              onDecrease={handleDecreaseQuantity}
              onCheckout={handleOpenCheckout}
            />
          </aside>
        </div>
      )}{' '}
    </div>
  )
}

export default App

// Проверка автоматического форматирования
