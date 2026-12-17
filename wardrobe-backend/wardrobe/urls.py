from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    HealthView,
    LoginView,
    MeView,
    CambiaPasswordView,
    GeneraPasswordView,
    UtentiListCreateView,
    UtentiDetailView,
    UtentiReimpostaPasswordView,
    RuoliMetaView,
    CostumiListCreateView,
    CostumiDetailView,
    CostumiMetaView,
    CostumeImageView,
    CostumeFotoListCreateView,
    CostumeFotoDetailView,
    CostumeFotoPrincipaleView,
    CostumeDisponibilitaView,
    InventarioListView,
    InventarioCreateView,
    PrenotazioniListCreateView,
    PrenotazioneDetailView,
    PrenotazioneAnnullaView,
    ListeListCreateView,
    ListaDetailView,
    ListaVoceAppendView,
    CategorieListCreateView,
    CategoriaDetailView,
    TagListCreateView,
    TagDetailView,
)

app_name = 'wardrobe'

urlpatterns = [
    path('health/', HealthView.as_view(), name='health'),
    path('login/', LoginView.as_view(), name='login'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('me/', MeView.as_view(), name='me'),
    path('me/cambia-password/', CambiaPasswordView.as_view(), name='me-cambia-password'),

    path('utenti/', UtentiListCreateView.as_view(), name='utenti-list-create'),
    path('utenti/genera-password/', GeneraPasswordView.as_view(), name='utenti-genera-password'),
    path('utenti/ruoli/', RuoliMetaView.as_view(), name='utenti-ruoli'),
    path(
        'utenti/<int:pk>/reimposta-password/',
        UtentiReimpostaPasswordView.as_view(),
        name='utenti-reimposta-password',
    ),
    path('utenti/<int:pk>/', UtentiDetailView.as_view(), name='utenti-detail'),

    path('costumi/', CostumiListCreateView.as_view(), name='costumi-list-create'),
    path('costumi/meta/', CostumiMetaView.as_view(), name='costumi-meta'),
    path('costumi/<int:pk>/immagine/', CostumeImageView.as_view(), name='costumi-immagine'),
    path('costumi/<int:pk>/foto/', CostumeFotoListCreateView.as_view(), name='costumi-foto-list-create'),
    path(
        'costumi/<int:pk>/foto/<int:foto_id>/principale/',
        CostumeFotoPrincipaleView.as_view(),
        name='costumi-foto-principale',
    ),
    path(
        'costumi/<int:pk>/foto/<int:foto_id>/',
        CostumeFotoDetailView.as_view(),
        name='costumi-foto-detail',
    ),
    path('costumi/<int:pk>/disponibilita/', CostumeDisponibilitaView.as_view(), name='costumi-disponibilita'),
    path('costumi/<int:pk>/', CostumiDetailView.as_view(), name='costumi-detail'),

    path('prenotazioni/', PrenotazioniListCreateView.as_view(), name='prenotazioni-list-create'),
    path('prenotazioni/<int:pk>/', PrenotazioneDetailView.as_view(), name='prenotazioni-detail'),
    path('prenotazioni/<int:pk>/annulla/', PrenotazioneAnnullaView.as_view(), name='prenotazioni-annulla'),

    path('liste/', ListeListCreateView.as_view(), name='liste-list-create'),
    path('liste/<int:pk>/voci/', ListaVoceAppendView.as_view(), name='liste-voce-append'),
    path('liste/<int:pk>/', ListaDetailView.as_view(), name='liste-detail'),

    path('categorie/', CategorieListCreateView.as_view(), name='categorie-list-create'),
    path('categorie/<slug:slug>/', CategoriaDetailView.as_view(), name='categorie-detail'),

    path('tags/', TagListCreateView.as_view(), name='tags-list-create'),
    path('tags/<int:pk>/', TagDetailView.as_view(), name='tags-detail'),

    path('inventario/', InventarioListView.as_view(), name='inventario-list'),
    path('inventario/create/', InventarioCreateView.as_view(), name='inventario-create'),
]
