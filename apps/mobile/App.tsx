import React, { useState } from 'react';
import { StyleSheet, Text, View, SafeAreaView, StatusBar, ScrollView, TouchableOpacity } from 'react-native';
import type { Brief, DailyStory, TimelineOp } from '@bdm/shared';

const MOCK_DAILY_STORY: DailyStory = {
  id: "story-today",
  niche: "saas",
  hookType: "pain_point",
  hookText: "Günde en az 2 saatinizi alan manuel işleri hala elle mi yapıyorsunuz?",
  targetPlatform: "instagram_reels",
  scenes: [
    {
      sceneNumber: 1,
      durationSeconds: 3,
      spokenText: "Günde en az 2 saatinizi alan manuel işleri hala elle mi yapıyorsunuz?",
      visualCue: "Bilgisayar başında yorgun bir kullanıcı, hızlı klavye vuruşları (B-roll)"
    },
    {
      sceneNumber: 2,
      durationSeconds: 10,
      spokenText: "Yapay zeka araçları artık iş akışınızı arka planda tamamen otomatikleştiriyor.",
      visualCue: "SaaS otomasyon panosu arayüzü ve akıcı geçişler"
    },
    {
      sceneNumber: 3,
      durationSeconds: 12,
      spokenText: "Tek satır kod yazmadan bu sistemi kurmanın 3 püf noktası var.",
      visualCue: "Adım adım kurulum ekranı ve ekranda beliren vurgu okları"
    },
    {
      sceneNumber: 4,
      durationSeconds: 5,
      spokenText: "Ücretsiz şablon için yoruma 'OTOMASYON' yazın!",
      visualCue: "Ekranda beliren CTA animasyonu ve profil bağlantısı"
    }
  ],
  callToAction: "Ücretsiz şablon için yoruma 'OTOMASYON' yazın!",
  estimatedDurationSeconds: 30,
  createdAt: new Date().toISOString()
};

const MOCK_MOBILE_BRIEFS: Brief[] = [
  {
    id: "mob-001",
    campaignId: "camp-01",
    brandId: "brand-bdm",
    title: "Yaz Koleksiyonu TikTok Reels",
    description: "Yeni spor giyim lansmanımız için 3 adet dinamik dikey video kurgusu.",
    category: "fitness",
    budgetCents: 1500000,
    deadline: new Date(Date.now() + 86400000 * 7).toISOString(),
    status: "published",
    guidelines: ["9:16 dikey", "İlk 3 saniye kanca", "Marka müziği"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  },
  {
    id: "mob-002",
    campaignId: "camp-02",
    brandId: "brand-bdm",
    title: "SaaS Tanıtım Viral Kanca Videosu",
    description: "Yapay zeka video editörü ürünümüz için problem-çözüm formatında CapCut tarzı edit.",
    category: "saas",
    budgetCents: 2500000,
    deadline: new Date(Date.now() + 86400000 * 5).toISOString(),
    status: "published",
    guidelines: ["Hızlı geçişler", "Altyazı zorunlu"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  }
];

const INITIAL_MOBILE_OPS: TimelineOp[] = [
  {
    id: "mob-op-1",
    type: "trim",
    startTimeMs: 0,
    endTimeMs: 3000,
    params: { action: "silence_removal" },
    appliedAt: new Date().toISOString()
  },
  {
    id: "mob-op-2",
    type: "caption",
    startTimeMs: 3000,
    endTimeMs: 7000,
    params: { text: "Viral Kanca: Bu Fırsatı Kaçırma!" },
    appliedAt: new Date().toISOString()
  }
];

export default function App() {
  const [appliedBriefs, setAppliedBriefs] = useState<string[]>([]);
  const [copiedHook, setCopiedHook] = useState(false);
  const [timelineOps, setTimelineOps] = useState<TimelineOp[]>(INITIAL_MOBILE_OPS);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);

  const handleApply = (briefId: string) => {
    if (!appliedBriefs.includes(briefId)) {
      setAppliedBriefs([...appliedBriefs, briefId]);
    }
  };

  const handleCopyHook = () => {
    setCopiedHook(true);
    setTimeout(() => setCopiedHook(false), 2000);
  };

  const handleSimulateVoice = () => {
    const newOp: TimelineOp = {
      id: `mob-op-${Date.now()}`,
      type: "b_roll",
      startTimeMs: 7000,
      endTimeMs: 12000,
      params: { assetKey: "broll-creator-view" },
      appliedAt: new Date().toISOString()
    };
    setTimelineOps([...timelineOps, newOp]);
    setVoiceNotice("🎤 'Arkaya B-roll ekle' uygulandı!");
    setTimeout(() => setVoiceNotice(null), 2500);
  };

  const handleUndo = () => {
    if (timelineOps.length > 0) {
      setTimelineOps(timelineOps.slice(0, -1));
      setVoiceNotice("↩ Son işlem geri alındı.");
      setTimeout(() => setVoiceNotice(null), 2000);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" />
      <ScrollView contentContainerStyle={styles.scrollContent}>
        {/* Başlık Alanı */}
        <View style={styles.header}>
          <Text style={styles.brandBadge}>BDM MEDIA CREATOR</Text>
          <Text style={styles.mainTitle}>Creator Mobil Stüdyo</Text>
          <Text style={styles.headerDesc}>
            AI sesli kurgu, günlük dikey hikaye ilhamı ve marka briefleri tek ekranda.
          </Text>
        </View>

        {/* Sesli AI Hızlı Kurgu Kartı (Spec 0004) */}
        <View style={styles.editorCard}>
          <View style={styles.editorHeader}>
            <Text style={styles.editorTag}>🎙️ SESLİ AI KURGU</Text>
            <Text style={styles.editorCount}>{timelineOps.length} İşlem</Text>
          </View>

          <Text style={styles.editorDesc}>
            Mikrofona konuşarak videonuzu kesin, altyazı veya B-roll ekleyin:
          </Text>

          {/* Aktif Timeline İşlem Rozetleri */}
          <View style={styles.opsContainer}>
            {timelineOps.map((op, idx) => (
              <View key={op.id} style={styles.opBadge}>
                <Text style={styles.opBadgeText}>
                  #{idx + 1} {op.type.toUpperCase()}: {(op.startTimeMs / 1000).toFixed(1)}s - {(op.endTimeMs / 1000).toFixed(1)}s
                </Text>
              </View>
            ))}
          </View>

          {voiceNotice && (
            <Text style={styles.voiceNoticeText}>{voiceNotice}</Text>
          )}

          <View style={styles.editorActionsRow}>
            <TouchableOpacity
              style={styles.voiceActionButton}
              onPress={handleSimulateVoice}
            >
              <Text style={styles.voiceActionText}>🎤 Sesli Komut Ver</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.undoButton, timelineOps.length === 0 && styles.disabledButton]}
              onPress={handleUndo}
              disabled={timelineOps.length === 0}
            >
              <Text style={styles.undoButtonText}>↩ Geri Al</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Günün AI İlhamı & Kancası Kartı (Spec 0003) */}
        <View style={styles.storyCard}>
          <View style={styles.storyHeader}>
            <View style={styles.storyBadgeRow}>
              <Text style={styles.storyTag}>⚡ GÜNÜN İLHAMI</Text>
              <Text style={styles.nicheBadge}>#{MOCK_DAILY_STORY.niche.toUpperCase()}</Text>
            </View>
            <Text style={styles.durationTag}>⏱ {MOCK_DAILY_STORY.estimatedDurationSeconds}s</Text>
          </View>

          <Text style={styles.storyHookQuote}>"{MOCK_DAILY_STORY.hookText}"</Text>

          {/* Sahne Çekim İpuçları */}
          <View style={styles.scenesContainer}>
            <Text style={styles.scenesTitle}>9:16 Sahne Yönergeleri:</Text>
            {MOCK_DAILY_STORY.scenes.map((scene) => (
              <View key={scene.sceneNumber} style={styles.sceneRow}>
                <Text style={styles.sceneNumber}>S{scene.sceneNumber}</Text>
                <View style={styles.sceneTextContainer}>
                  <Text style={styles.sceneSpoken}>{scene.spokenText}</Text>
                  <Text style={styles.sceneVisual}>🎬 {scene.visualCue}</Text>
                </View>
              </View>
            ))}
          </View>

          <TouchableOpacity
            style={[styles.copyButton, copiedHook && styles.copiedButton]}
            onPress={handleCopyHook}
          >
            <Text style={styles.copyButtonText}>
              {copiedHook ? '✓ Kanca Kopyalandı!' : '📋 Kancayı Kopyala & Çekime Başla'}
            </Text>
          </TouchableOpacity>
        </View>

        {/* Açık Briefler Bölümü */}
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Açık Kampanya Briefleri</Text>
        </View>

        {/* Brief Kartları */}
        {MOCK_MOBILE_BRIEFS.map((brief) => {
          const isApplied = appliedBriefs.includes(brief.id);
          return (
            <View key={brief.id} style={styles.card}>
              <View style={styles.cardHeader}>
                <Text style={styles.categoryBadge}>#{brief.category.toUpperCase()}</Text>
                <View style={styles.statusPill}>
                  <Text style={styles.statusPillText}>AÇIK BRİEF</Text>
                </View>
              </View>

              <Text style={styles.cardTitle}>{brief.title}</Text>
              <Text style={styles.cardDesc}>{brief.description}</Text>

              <View style={styles.guidelinesRow}>
                {brief.guidelines.map((g, idx) => (
                  <Text key={idx} style={styles.guidelineTag}>
                    ✓ {g}
                  </Text>
                ))}
              </View>

              <View style={styles.cardFooter}>
                <View>
                  <Text style={styles.budgetLabel}>Bütçe</Text>
                  <Text style={styles.budgetValue}>
                    {(brief.budgetCents / 100).toLocaleString('tr-TR')} ₺
                  </Text>
                </View>

                <TouchableOpacity
                  style={[styles.applyButton, isApplied && styles.appliedButton]}
                  onPress={() => handleApply(brief.id)}
                  disabled={isApplied}
                >
                  <Text style={styles.applyButtonText}>
                    {isApplied ? '✓ Başvuruldu' : 'Hemen Başvur'}
                  </Text>
                </TouchableOpacity>
              </View>
            </View>
          );
        })}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  scrollContent: {
    padding: 20,
    paddingBottom: 40,
  },
  header: {
    marginBottom: 20,
    alignItems: 'center',
  },
  brandBadge: {
    color: '#818CF8',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.5,
    marginBottom: 6,
  },
  mainTitle: {
    color: '#FFFFFF',
    fontSize: 22,
    fontWeight: '800',
    textAlign: 'center',
    marginBottom: 8,
  },
  headerDesc: {
    color: '#9CA3AF',
    fontSize: 13,
    textAlign: 'center',
    lineHeight: 18,
    maxWidth: 320,
  },
  // Sesli Editör Kartı Stilleri (Spec 0004)
  editorCard: {
    backgroundColor: 'rgba(30, 27, 75, 0.6)',
    borderRadius: 16,
    padding: 16,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#8B5CF6',
  },
  editorHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  editorTag: {
    backgroundColor: '#8B5CF6',
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '800',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  editorCount: {
    color: '#C4B5FD',
    fontSize: 12,
    fontWeight: '700',
  },
  editorDesc: {
    color: '#D1D5DB',
    fontSize: 12,
    marginBottom: 10,
    lineHeight: 16,
  },
  opsContainer: {
    flexDirection: 'column',
    gap: 6,
    marginBottom: 10,
  },
  opBadge: {
    backgroundColor: 'rgba(139, 92, 246, 0.15)',
    borderWidth: 1,
    borderColor: 'rgba(139, 92, 246, 0.3)',
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  opBadgeText: {
    color: '#DDD6FE',
    fontSize: 11,
    fontWeight: '600',
  },
  voiceNoticeText: {
    color: '#34D399',
    fontSize: 12,
    fontWeight: '700',
    marginBottom: 8,
  },
  editorActionsRow: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 4,
  },
  voiceActionButton: {
    flex: 1,
    backgroundColor: '#8B5CF6',
    paddingVertical: 9,
    borderRadius: 8,
    alignItems: 'center',
  },
  voiceActionText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  undoButton: {
    backgroundColor: 'rgba(255, 255, 255, 0.1)',
    paddingHorizontal: 16,
    paddingVertical: 9,
    borderRadius: 8,
    alignItems: 'center',
  },
  undoButtonText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
  disabledButton: {
    opacity: 0.5,
  },
  // Günlük İlham Kartı Stilleri
  storyCard: {
    backgroundColor: 'rgba(17, 24, 39, 0.75)',
    borderRadius: 16,
    padding: 16,
    marginBottom: 24,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.08)',
  },
  storyHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 10,
  },
  storyBadgeRow: {
    flexDirection: 'row',
    gap: 8,
  },
  storyTag: {
    backgroundColor: '#6366F1',
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '800',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  nicheBadge: {
    backgroundColor: 'rgba(255, 255, 255, 0.1)',
    color: '#E0E7FF',
    fontSize: 11,
    fontWeight: '700',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  durationTag: {
    color: '#34D399',
    fontSize: 12,
    fontWeight: '700',
  },
  storyHookQuote: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '700',
    lineHeight: 20,
    marginBottom: 12,
  },
  scenesContainer: {
    backgroundColor: 'rgba(0, 0, 0, 0.3)',
    borderRadius: 10,
    padding: 10,
    marginBottom: 12,
  },
  scenesTitle: {
    color: '#A5B4FC',
    fontSize: 12,
    fontWeight: '700',
    marginBottom: 6,
  },
  sceneRow: {
    flexDirection: 'row',
    marginBottom: 6,
    gap: 8,
  },
  sceneNumber: {
    color: '#818CF8',
    fontSize: 11,
    fontWeight: '800',
    width: 22,
  },
  sceneTextContainer: {
    flex: 1,
  },
  sceneSpoken: {
    color: '#F3F4F6',
    fontSize: 12,
    lineHeight: 16,
  },
  sceneVisual: {
    color: '#9CA3AF',
    fontSize: 10,
    marginTop: 2,
  },
  copyButton: {
    backgroundColor: '#6366F1',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  copiedButton: {
    backgroundColor: '#10B981',
  },
  copyButtonText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '700',
  },
  // Brief Kartı Stilleri
  sectionHeader: {
    marginBottom: 12,
  },
  sectionTitle: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
  },
  card: {
    backgroundColor: 'rgba(17, 24, 39, 0.8)',
    borderRadius: 14,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.08)',
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  categoryBadge: {
    color: '#818CF8',
    fontSize: 11,
    fontWeight: '700',
  },
  statusPill: {
    backgroundColor: 'rgba(99, 102, 241, 0.15)',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#6366F1',
  },
  statusPillText: {
    color: '#A5B4FC',
    fontSize: 10,
    fontWeight: '800',
  },
  cardTitle: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
    marginBottom: 6,
  },
  cardDesc: {
    color: '#9CA3AF',
    fontSize: 13,
    lineHeight: 18,
    marginBottom: 10,
  },
  guidelinesRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginBottom: 12,
  },
  guidelineTag: {
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    color: '#D1D5DB',
    fontSize: 11,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: 'rgba(255, 255, 255, 0.06)',
  },
  budgetLabel: {
    color: '#9CA3AF',
    fontSize: 11,
  },
  budgetValue: {
    color: '#10B981',
    fontSize: 15,
    fontWeight: '800',
  },
  applyButton: {
    backgroundColor: '#6366F1',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 8,
  },
  appliedButton: {
    backgroundColor: '#10B981',
  },
  applyButtonText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '700',
  },
});
