import { useEffect, useRef, useState } from 'react'
import './App.css'
import ProductList from './components/ProductList'
import Cart from './components/Cart'
import LoginForm from './components/LoginForm'
import RegisterForm from './components/RegisterForm'
import CheckoutForm from './components/CheckoutForm'
import CookDashboard from './components/CookDashboard'
import OrderHistory from './components/OrderHistory'
import {
  getProducts,
  getOrders,
  loginUser,
  getProfile,
  logoutUser,
  registerUser,
  refreshAccessToken,
} from './services/api'
import useCart from './hooks/useCart'
import heroFood from './assets/hero-food.webp'
import logo from './assets/food-platform-logo.svg'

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
  // Восстанавливаем авторизацию после перезагрузки вкладки
  const [accessToken, setAccessToken] = useState(() => sessionStorage.getItem('accessToken'))
  // Refresh-токен потребуется для выхода из аккаунта
  const [refreshToken, setRefreshToken] = useState(() => sessionStorage.getItem('refreshToken'))

  // Данные авторизованного пользователя
  // null означает, что профиль пока не загружен
  const [profile, setProfile] = useState(() => {
    const savedProfile = sessionStorage.getItem('profile')

    try {
      return savedProfile ? JSON.parse(savedProfile) : null
    } catch {
      return null
    }
  })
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
  // Счётчик для обновления каталога после сохранения отзыва
  const [productsRefreshKey, setProductsRefreshKey] = useState(0)
  // Управляет открытием окна авторизации
  const [isAuthOpen, setIsAuthOpen] = useState(false)
  // Управляет открытием боковой панели корзины
  const [isCartOpen, setIsCartOpen] = useState(false)
  // Открыта ли панель истории заказов
  const [isOrdersOpen, setIsOrdersOpen] = useState(false)
  // Управляет открытием окна оформления заказа
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false)
  // Открыта ли панель повара
  const [isCookDashboardOpen, setIsCookDashboardOpen] = useState(false)
  // Количество новых заказов для уведомления повара
  const [newCookOrdersCount, setNewCookOrdersCount] = useState(0)
  // Запоминаем предыдущее количество новых заказов
  // Запоминаем ID новых заказов, которые уже были обнаружены
  const knownNewOrderIdsRef = useRef(null)
  // Текст уведомления для повара
  const [newOrderNotification, setNewOrderNotification] = useState('')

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
      // Запоминаем авторизацию в текущей вкладке
      sessionStorage.setItem('accessToken', tokens.access)
      sessionStorage.setItem('refreshToken', tokens.refresh)
      sessionStorage.setItem('profile', JSON.stringify(userData))
      // Пользователь вошёл — уведомление о регистрации больше не нужно
      setRegistrationMessage('')
      // Закрываем окно только после успешной загрузки профиля
      setIsAuthOpen(false)
    } catch (err) {
      // Сбрасываем авторизацию
      setAccessToken(null)
      setRefreshToken(null)
      sessionStorage.removeItem('accessToken')
      sessionStorage.removeItem('refreshToken')
      sessionStorage.removeItem('profile')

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

      // Сохраняем новый токен, чтобы после F5 не восстановился старый
      sessionStorage.setItem('accessToken', data.access)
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

      // Удаляем сохранённую авторизацию
      sessionStorage.removeItem('accessToken')
      sessionStorage.removeItem('refreshToken')
      sessionStorage.removeItem('profile')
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

  // Проверяем новые заказы, даже когда панель повара закрыта
  useEffect(() => {
    const isCook = profile && ['COOK', 'ADMIN'].includes(profile.role)

    if (!isCook || !accessToken) {
      knownNewOrderIdsRef.current = null
      setNewCookOrdersCount(0)
      setNewOrderNotification('')
      return
    }

    let isActive = true

    async function checkNewOrders() {
      try {
        let data

        try {
          data = await getOrders(accessToken)
        } catch (err) {
          if (err.message !== 'ACCESS_TOKEN_INVALID') {
            throw err
          }

          // Обновляем JWT и повторяем запрос
          const newToken = await handleRefreshToken(refreshToken)
          data = await getOrders(newToken)
        }

        // Обновляем данные, только если эффект ещё работает
        if (isActive) {
          // Получаем номера новых заказов
          const newOrderIds = data
            .filter((order) => order.status === 'NEW')
            .map((order) => order.id)

          // Если предыдущая проверка уже была
          if (knownNewOrderIdsRef.current !== null) {
            // Ищем заказы, которых раньше не было
            const appearedIds = newOrderIds.filter(
              (id) => !knownNewOrderIdsRef.current.includes(id),
            )

            if (appearedIds.length > 0) {
              setNewOrderNotification(
                appearedIds.length === 1
                  ? `🔔 Поступил новый заказ №${appearedIds[0]}`
                  : `🔔 Поступило новых заказов: ${appearedIds.length}`,
              )
            }
          }

          // Запоминаем актуальные номера заказов
          knownNewOrderIdsRef.current = newOrderIds

          // Обновляем счётчик
          setNewCookOrdersCount(newOrderIds.length)
        }
      } catch (err) {
        console.error('Не удалось проверить новые заказы:', err)
      }
    }

    // Первая проверка сразу после входа
    checkNewOrders()

    // Затем каждые 20 секунд
    const intervalId = setInterval(checkNewOrders, 20000)

    return () => {
      isActive = false
      clearInterval(intervalId)
    }
  }, [accessToken, refreshToken, profile?.role])

  useEffect(() => {
    let cancelled = false

    async function loadProducts() {
      try {
        setLoading(true)
        setError('')

        // Получаем актуальные данные каталога
        const data = await getProducts()

        if (!cancelled) {
          setProducts(data)

          // Синхронизируем корзину с каталогом
          syncCartWithProducts(data)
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

    // Первая загрузка каталога
    loadProducts()

    // Обновляем каталог каждые 20 секунд
    const intervalId = setInterval(() => {
      // Не отправляем запросы из неактивной вкладки
      if (!document.hidden) {
        loadProducts()
      }
    }, 20000)

    // Останавливаем таймер при завершении эффекта
    return () => {
      cancelled = true
      clearInterval(intervalId)
    }
  }, [productsRefreshKey])

  return (
    <div className="app">
      {/* Уведомление о новых заказах */}
      {newOrderNotification && (
        <div className="cook-notification" role="status">
          <span>{newOrderNotification}</span>

          <button
            type="button"
            onClick={() => {
              setNewOrderNotification('')
              setIsCookDashboardOpen(true)
            }}
          >
            Посмотреть
          </button>

          <button
            type="button"
            onClick={() => setNewOrderNotification('')}
            aria-label="Закрыть уведомление"
          >
            ×
          </button>
        </div>
      )}
      {/* Главная шапка сайта */}
      <header className="site-header">
        {/* Название платформы */}
        <a href="#home" className="site-logo">
          <img src={logo} className="site-logo-icon" alt="Логотип Food Platform" />
          <span>Food Platform</span>
        </a>

        {/* Навигация по разделам */}
        <nav className="site-nav" aria-label="Основная навигация">
          <a href="#home">Главная</a>
          <a href="#menu">Меню</a>
          <a href="#promotions">Акции</a>
          <a href="#about">О нас</a>
        </nav>

        {/* Панель доступна только повару и администратору */}
        {profile && ['COOK', 'ADMIN'].includes(profile.role) && (
          <button
            type="button"
            className="header-login"
            onClick={() => setIsCookDashboardOpen(true)}
          >
            👨‍🍳 Панель повара
            {newCookOrdersCount > 0 && (
              <span className="cook-header-count">{newCookOrdersCount}</span>
            )}
          </button>
        )}

        {/* История заказов доступна авторизованным пользователям */}
        {profile && (
          <button
            type="button"
            className="header-login"
            onClick={() => {
              setIsCartOpen(false)
              setIsOrdersOpen(true)
            }}
          >
            📦 Мои заказы
          </button>
        )}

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
      {/* Рекламный баннер с промокодом */}
      <section id="promotions" className="promo-banner">
        <div className="promo-banner-content">
          <span>🎁 Выгодное предложение</span>

          <h2>Скидка 10% на заказ от 5 000 ₽</h2>

          <p>Больше любимых блюд — больше выгоды!</p>
        </div>

        <div className="promo-banner-code">
          <span>Ваш промокод</span>

          <strong>FOOD10</strong>

          <button
            type="button"
            onClick={async (event) => {
              const button = event.currentTarget

              try {
                await navigator.clipboard.writeText('FOOD10')
                button.textContent = 'Скопировано!'
              } catch {
                button.textContent = 'Код: FOOD10'
              }
            }}
          >
            Скопировать
          </button>
        </div>
      </section>{' '}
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
              className="<auth-close>"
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
        {/* Информация о платформе */}
        <section id="about" className="info-section about-section">
          <span className="info-label">🌿 Готовим с душой</span>

          <h2>О Food Platform</h2>

          <p>
            Food Platform — платформа заказа домашней и ресторанной еды с доставкой и самовывозом.
          </p>

          <div className="about-features">
            <div>
              <span>👨‍🍳</span>
              <h3>Готовим под заказ</h3>
              <p>Любимые блюда для вас и вашей семьи.</p>
            </div>

            <div>
              <span>🚚</span>
              <h3>Удобное получение</h3>
              <p>Доставка или самовывоз.</p>
            </div>

            <div>
              <span>💬</span>
              <h3>Прямое общение</h3>
              <p>Связь с поваром через чат заказа.</p>
            </div>

            <div>
              <span>⭐</span>
              <h3>Честные отзывы</h3>
              <p>Оценки от покупателей, получивших заказ.</p>
            </div>
          </div>
        </section>{' '}
      </main>
      {/* Панель управления заказами для сотрудников */}
      {isCookDashboardOpen && profile && ['COOK', 'ADMIN'].includes(profile.role) && (
        <div className="checkout-overlay" onClick={() => setIsCookDashboardOpen(false)}>
          <section
            className="checkout-modal cook-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Панель повара"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              className="checkout-close"
              onClick={() => setIsCookDashboardOpen(false)}
              aria-label="Закрыть панель повара"
            >
              ×
            </button>

            <CookDashboard
              accessToken={accessToken}
              currentUserId={profile.id}
              onRefreshToken={() => handleRefreshToken(refreshToken)}
              onNewOrdersCountChange={setNewCookOrdersCount}
            />
          </section>
        </div>
      )}{' '}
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
      {/* Выдвижная панель истории заказов */}
      {profile && isOrdersOpen && (
        <div className="cart-overlay" onClick={() => setIsOrdersOpen(false)}>
          <aside
            className="cart-drawer orders-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Мои заказы"
            onClick={(event) => event.stopPropagation()}
          >
            {/* Кнопка закрытия истории */}
            <button
              type="button"
              className="cart-close"
              onClick={() => setIsOrdersOpen(false)}
              aria-label="Закрыть историю заказов"
            >
              ×
            </button>
            <OrderHistory
              accessToken={accessToken}
              currentUserId={profile.id}
              onRefreshToken={() => handleRefreshToken(refreshToken)}
              refreshKey={ordersRefreshKey}
              onReviewSaved={() => setProductsRefreshKey((prev) => prev + 1)}
            />
          </aside>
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
