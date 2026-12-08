from django.urls import path

from .views import (
    HealthView,
    LoginView,
    CostumiListCreateView,
    CostumiDetailView,
    CostumiMetaView,
    CostumeImageView,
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
)

app_name = 'wardrobe'

urlpatterns = [
    path('health/', HealthView.as_view(), name='health'),
    path('login/', LoginView.as_view(), name='login'),

    path('costumi/', CostumiListCreateView.as_view(), name='costumi-list-create'),
    path('costumi/meta/', CostumiMetaView.as_view(), name='costumi-meta'),
    path('costumi/<int:pk>/immagine/', CostumeImageView.as_view(), name='costumi-immagine'),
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

    path('inventario/', InventarioListView.as_view(), name='inventario-list'),
    path('inventario/create/', InventarioCreateView.as_view(), name='inventario-create'),
]
