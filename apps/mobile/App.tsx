import React, { useState } from 'react';
import { StyleSheet, Text, View, SafeAreaView, StatusBar, ScrollView, TouchableOpacity } from 'react-native';
import type { Brief } from '@bdm/shared';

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

export default function App() {
  const [appliedBriefs, setAppliedBriefs] = useState<string[]>([]);

  const handleApply = (briefId: string) => {
    if (!appliedBriefs.includes(briefId)) {
      setAppliedBriefs([...appliedBriefs, briefId]);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" />
      <ScrollView contentContainerStyle={styles.scrollContent}>
        {/* Başlık Alanı */}
        <View style={styles.header}>
          <Text style={styles.brandBadge}>BDM MEDIA CREATOR</Text>
          <Text style={styles.mainTitle}>Açık Kampanya Briefleri</Text>
          <Text style={styles.headerDesc}>
            Markaların dikey video ve Reels brieflerine tek tıkla başvurun, üretime başlayın.
          </Text>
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

              {/* Yönergeler */}
              <View style={styles.guidelinesRow}>
                {brief.guidelines.map((g, idx) => (
                  <Text key={idx} style={styles.guidelineTag}>
                    ✓ {g}
                  </Text>
                ))}
              </View>

              {/* Alt Bilgi: Bütçe ve Başvur Butonu */}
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
    marginBottom: 24,
  },
  brandBadge: {
    color: '#818CF8',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 6,
  },
  mainTitle: {
    color: '#F9FAFB',
    fontSize: 24,
    fontWeight: '800',
    marginBottom: 8,
  },
  headerDesc: {
    color: '#9CA3AF',
    fontSize: 14,
    lineHeight: 20,
  },
  card: {
    backgroundColor: '#111827',
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.08)',
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  categoryBadge: {
    color: '#818CF8',
    fontSize: 11,
    fontWeight: '700',
  },
  statusPill: {
    backgroundColor: 'rgba(99, 102, 241, 0.15)',
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(99, 102, 241, 0.3)',
  },
  statusPillText: {
    color: '#818CF8',
    fontSize: 11,
    fontWeight: '600',
  },
  cardTitle: {
    color: '#F9FAFB',
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 8,
  },
  cardDesc: {
    color: '#9CA3AF',
    fontSize: 13,
    lineHeight: 18,
    marginBottom: 14,
  },
  guidelinesRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginBottom: 16,
  },
  guidelineTag: {
    color: '#D1D5DB',
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    fontSize: 11,
    paddingVertical: 2,
    paddingHorizontal: 6,
    borderRadius: 4,
  },
  cardFooter: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    borderTopWidth: 1,
    borderTopColor: 'rgba(255, 255, 255, 0.06)',
    paddingTop: 12,
  },
  budgetLabel: {
    color: '#6B7280',
    fontSize: 11,
  },
  budgetValue: {
    color: '#10B981',
    fontSize: 16,
    fontWeight: '700',
  },
  applyButton: {
    backgroundColor: '#6366F1',
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 8,
  },
  appliedButton: {
    backgroundColor: '#065F46',
  },
  applyButtonText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '700',
  },
});
