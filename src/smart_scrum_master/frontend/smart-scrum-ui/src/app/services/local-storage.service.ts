import { Injectable } from '@angular/core';

export enum TicketStatus {
  PENDING = 'PENDING',
  SYNCED = 'SYNCED',
  MODIFIED = 'MODIFIED',
  FAILED = 'FAILED'
}

export interface AssignedSprint {
  sprintId: string;
  sprintName: string;
}

export interface AssignedVersion {
  versionId: string;
  versionName: string;
}

export interface LocalTicket {
  localId: string;
  jiraId: string | null;
  title: string;
  description: string;
  status: TicketStatus;
  createdAt: Date;
  modifiedAt: Date;
  syncedAt: Date | null;
  syncError: string | null;
  retryCount: number;
  meetingId: string | null;
  metadata: {
    transIds: string[];
    topics: string[];
  };
  assignedSprint?: AssignedSprint | null;
  assignedEpic?: string | null;
  assignedVersions?: AssignedVersion[];
}

@Injectable({
  providedIn: 'root'
})
export class LocalStorageService {
  private readonly STORAGE_KEY = 'smart-scrum-tickets';

  constructor() {
    console.log('💾 LocalStorageService initialized');
  }

  async saveTicket(ticket: LocalTicket): Promise<void> {
    console.log('💾 Saving ticket:', ticket.localId, ticket.title);
    const tickets = await this.getAllTickets();
    const index = tickets.findIndex(t => t.localId === ticket.localId);

    if (index >= 0) {
      tickets[index] = ticket;
    } else {
      tickets.push(ticket);
    }

    localStorage.setItem(this.STORAGE_KEY, JSON.stringify(tickets));
    console.log('✅ Ticket saved. Total tickets:', tickets.length);
  }

  async getAllTickets(): Promise<LocalTicket[]> {
    try {
      const data = localStorage.getItem(this.STORAGE_KEY);
      if (!data) {
        console.log('📥 No tickets in storage');
        return [];
      }

      const tickets = JSON.parse(data);
      const converted = tickets.map((t: any) => ({
        ...t,
        createdAt: new Date(t.createdAt),
        modifiedAt: new Date(t.modifiedAt),
        syncedAt: t.syncedAt ? new Date(t.syncedAt) : null
      }));

      console.log(`📥 Loaded ${converted.length} tickets from storage`);
      return converted;
    } catch (error) {
      console.error('❌ Error loading tickets:', error);
      return [];
    }
  }

  async getTicket(localId: string): Promise<LocalTicket | null> {
    const tickets = await this.getAllTickets();
    return tickets.find(t => t.localId === localId) || null;
  }

  async updateTicket(localId: string, updates: Partial<LocalTicket>): Promise<void> {
    const ticket = await this.getTicket(localId);
    if (!ticket) {
      throw new Error(`Ticket ${localId} not found`);
    }

    const updatedTicket: LocalTicket = {
      ...ticket,
      ...updates,
      localId: ticket.localId,
      modifiedAt: new Date()
    };

    await this.saveTicket(updatedTicket);
  }

  async deleteTicket(localId: string): Promise<void> {
    const tickets = await this.getAllTickets();
    const filtered = tickets.filter(t => t.localId !== localId);
    localStorage.setItem(this.STORAGE_KEY, JSON.stringify(filtered));
    console.log('🗑️ Ticket deleted:', localId);
  }

  async bulkDelete(localIds: string[]): Promise<void> {
    const tickets = await this.getAllTickets();
    const filtered = tickets.filter(t => !localIds.includes(t.localId));
    localStorage.setItem(this.STORAGE_KEY, JSON.stringify(filtered));
    console.log(`🗑️ Deleted ${localIds.length} tickets`);
  }

  async getPendingTickets(): Promise<LocalTicket[]> {
    const tickets = await this.getAllTickets();
    return tickets.filter(t => t.status === TicketStatus.PENDING);
  }

  async getFailedTickets(): Promise<LocalTicket[]> {
    const tickets = await this.getAllTickets();
    return tickets.filter(t => t.status === TicketStatus.FAILED);
  }

  async clearAll(): Promise<void> {
    localStorage.removeItem(this.STORAGE_KEY);
    console.log('🗑️ All tickets cleared');
  }

  async getStorageStats(): Promise<{
    ticketCount: number;
    storageSize: number;
    pendingCount: number;
    syncedCount: number;
    failedCount: number;
  }> {
    const tickets = await this.getAllTickets();
    const data = localStorage.getItem(this.STORAGE_KEY);

    return {
      ticketCount: tickets.length,
      storageSize: data ? new Blob([data]).size : 0,
      pendingCount: tickets.filter(t => t.status === TicketStatus.PENDING).length,
      syncedCount: tickets.filter(t => t.status === TicketStatus.SYNCED).length,
      failedCount: tickets.filter(t => t.status === TicketStatus.FAILED).length
    };
  }

  async exportData(): Promise<string> {
    const tickets = await this.getAllTickets();
    return JSON.stringify(tickets, null, 2);
  }

  async importData(jsonData: string): Promise<void> {
    try {
      const tickets: LocalTicket[] = JSON.parse(jsonData);

      if (!Array.isArray(tickets)) {
        throw new Error('Invalid data format: expected an array of tickets');
      }

      let imported = 0;
      for (const ticket of tickets) {
        try {
          const importedTicket: LocalTicket = {
            ...ticket,
            createdAt: new Date(ticket.createdAt),
            modifiedAt: new Date(ticket.modifiedAt),
            syncedAt: ticket.syncedAt ? new Date(ticket.syncedAt) : null
          };

          await this.saveTicket(importedTicket);
          imported++;
        } catch (error) {
          console.error('Failed to import ticket:', ticket.localId, error);
        }
      }

      console.log(`✅ Imported ${imported} of ${tickets.length} tickets`);
    } catch (error) {
      console.error('Import data error:', error);
      throw new Error(`Failed to import data: ${error}`);
    }
  }
}
